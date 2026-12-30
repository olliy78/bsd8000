// Experiment for doc/design.md: a kernel overlay is a system segment.  The base text (page 0) and all data pages are the same in the
// segments 0, 5 and 6, page 4 is the overlay.  The number of the overlay is the segment of the PC: no mapper write, and an
// interrupt saves and restores it.
// Runs on the board model EM (EM1024 with mapper) of a5120emu, which is only read.  Cycles are those of its Z8000 core.
#include <cstdio>
#include <string>
#include "core/bus/k1520_bus.h"
#include "core/cards/em/em.h"
#include "core/cards/k3526/k3526.h"
#include "core/cards/em_netz/schatten.h"
#include "tools/z8000/z8k_asm.h"
#include <memory>
using St = Z8kStatus;
static K1520Bus bus; static K3526 ops;
static EM::Config cfg(){ EM::Config c; c.variante=EM::Variante::EM1024; c.mapper=true; c.einschalt_saat=4711; return c; }
static std::unique_ptr<emnetz::Schatten> net;   // netlist model, runs along and compares every cycle
static EM em(bus,cfg());
static void cyc(St st,uint8_t seg,uint16_t a,uint16_t v){ Z8kBusCycle c; c.st=st;c.system=true;c.seg=seg;c.addr=a;c.word=true;c.read=false; em.u8001().write(c,v);}
static void entry(bool i,unsigned seg,unsigned page,uint8_t phys,uint8_t prot){ cyc(St::MemData,64+seg,(page<<12)|(i?0x800:0),(phys<<8)|prot);}
static uint16_t w(uint32_t a){return em.peek(a)<<8|em.peek(a+1);}
static void sw(uint32_t a,uint16_t v){em.poke(a,v>>8);em.poke(a+1,v);}
static std::map<std::string,uint32_t> syms;
static void load(const char*src,uint32_t phys){ auto r=z8k::assemble(src); for(auto&e:r.errors){printf("asm %d: %s\n",e.line,e.text.c_str());} if(!r.errors.empty())exit(1); for(auto&[a,b]:r.image) em.poke(phys+(a&0xFFFF),b);}
// physical pages: 10 base text, 15 and 16 overlay text, 21 kernel data, 2F u page
static const char*BASE=R"(
 NONSEG
 ORG %0100                ! thunks: r4 = function, r1 = segment word of the overlay
f5: ld r4,#%4000          ! f5(a,b) in overlay 5
 ld r1,#%0500
 jp kov
 ORG %0110
g6: ld r4,#%4000          ! g6(a) in overlay 6
 ld r1,#%0600
 jp kov
 ORG %0120
h6: ld r4,#%4080          ! h6() in overlay 6, called by the interrupt handler
 ld r1,#%0600
 jp kov
 ORG %0140
kov: pop r5,@r15          ! return address
 push @r15,#kovret
 ld r7,%F800              ! return stack in the u page: reserve an entry, then fill it
 inc r7,#4
 ld %F800,r7
 ldctl r0,fcw
 ld r6,r0
 set r6,#15
 ldctl fcw,r6
 SEG
 ldar rr2,kov             ! r2 = segment of the caller
 ld r6,r2
 ld r2,r1
 ld r3,#kov1
 jp @rr2
kov1: ldctl fcw,r0        ! the same base text, now in the segment of the overlay
 NONSEG
 ld -4(r7),r5
 ld -2(r7),r6
 jp @r4
kovret: ld r7,%F800       ! rr2 is the result
 ld r5,-4(r7)
 ld r4,-2(r7)
 dec r7,#4
 ld %F800,r7
 ldctl r0,fcw
 ld r1,r0
 set r1,#15
 ld r6,r4
 ld r7,#kovr1
 ldctl fcw,r1
 SEG
 jp @rr6
kovr1: ldctl fcw,r0
 NONSEG
 jp @r5
 ORG %0200                ! kernel function in the base: kadd(a,b)
kadd: ld r2,2(r15)
 add r2,4(r15)
 ret
 ORG %0300                ! interrupt: calls h6 in overlay 6, whatever was running
 SEG
vih: sub r15,#16
 ldm @rr14,r0,#8
 ld r0,#%4000
 ldctl fcw,r0
 NONSEG
 call h6
 ld r0,#%C000
 ldctl fcw,r0
 SEG
 ldm r0,@rr14,#8
 add r15,#16
 iret
 NONSEG
 ORG %0400                ! test 1: f5(3,4), which calls g6(a) and that kadd
t1: push @r15,#4
 push @r15,#3
 call f5
 inc r15,#4
 ld %1010,r2
 halt
 ORG %0440                ! test 2: a function in the base through no thunk
t2: push @r15,#4
 push @r15,#3
 call kadd
 inc r15,#4
 halt
 ORG %0480                ! test 3: a leaf in an overlay
t3: call h6
 halt
 ORG %04C0                ! test 4: the same leaf called in the base
t4: call hb
 halt
hb: ld r1,%1002
 inc r1,#1
 ld %1002,r1
 ret
)";
static const char*OV5=R"(
 NONSEG
 ORG %4000                ! f5(a,b) = g6(a) * 10 + b
 push @r15,2(r15)
 call %0110
 inc r15,#2
 ld r5,r2
 add r2,r2
 add r2,r2
 add r2,r5
 add r2,r2
 add r2,4(r15)
 ret
)";
static const char*OV6=R"(
 NONSEG
 ORG %4000                ! g6(a) = kadd(a, 20)
 ld r2,2(r15)
 push @r15,#20
 push @r15,r2
 call %0200
 inc r15,#4
 ret
 ORG %4080                ! h6(): counts
 ld r1,%1002
 inc r1,#1
 ld %1002,r1
 ret
)";
static int hits, lastn;
static uint64_t run(uint16_t pc,int at=-1){ auto&u=em.u8001(); const uint16_t sp=0xFE00; u.fcw=0x5000; u.pcSeg=0; u.pc=pc; u.R14[1]=0; u.R15[1]=sp; u.R14[0]=0x1234;
  u.setVI(false); auto rs=u.runState(); rs.halted=false; u.setRunState(rs); sw(0x2F800,0xF900); uint64_t c0=u.cycles; int n=0;
  while(!u.halted()&&n<20000){ if(at>=0&&n==at){ int seg=u.pcSeg; u.setVI(true); u.step(); u.setVI(false); hits+=u.pcSeg==0&&u.pc>=0x300&&u.pc<0x340; (void)seg; n++; continue; } u.step(); n++; }
  if(u.R15[1]!=sp||u.R14[0]!=0x1234||w(0x2F800)!=0xF900||u.pcSeg!=0) printf("   BAD sp %04X fp %04X return stack %04X segment %d\n",u.R15[1],u.R14[0],w(0x2F800),u.pcSeg);
  if(n>=20000)printf("   HANG seg %d pc %04X\n",u.pcSeg,u.pc); lastn=n; return u.cycles-c0; }
int main(int argc,char**argv){ bool bad=argc>1;    // counter-check: segment 6 with another u page
  if(getenv("NETZ")){ net=std::make_unique<emnetz::Schatten>(em,emnetz::Zeitoption::ausUmgebung()); net->beimEnde=[](const emnetz::Befunde&b){ printf("netlist model: %s\n",b.bericht().c_str()); }; }
  ops.attachToBus(bus); em.attachToBus(); em.powerOn();
  bus.ioWrite(0xAA,0xCF);bus.ioWrite(0xAA,0xFF);bus.ioWrite(0xAB,0xCF);bus.ioWrite(0xAB,0x80); bus.ioWrite(0xA9,0x30); bus.ioWrite(0xA9,0x28);
  cyc(St::Io,0,0x80,0x00C0);
  for(int s=0;s<16;s++)for(int p=0;p<16;p++){entry(false,s,p,0,0);entry(true,s,p,0,0);}
  for(int s:{0,5,6}){ entry(true,s,0,0x10,1); entry(false,s,1,0x21,3); entry(false,s,15,bad&&s==6?0x3F:0x2F,3); }
  entry(true,5,4,0x15,1); entry(true,6,4,0x16,1);
  for(uint32_t p:{0x10000,0x15000,0x16000}) for(uint32_t a=0;a<0x1000;a+=2) sw(p+a,0x7A00);
  load(BASE,0x10000); load(OV5,0x15000-0x4000); load(OV6,0x16000-0x4000);
  sw(0x10002,0xC000);sw(0x10004,0);sw(0x10006,0x0400); sw(0x1003A,0xC000); sw(0x1003C,0); sw(0x1003E,0x0300);
  sw(0x21002,0);
  cyc(St::SpecialIo,0,0,0x50);     // MAPEN, PROTEN, context 0
  auto&u=em.u8001(); u.step(); u.psapSeg=0;u.psapOff=0;
  uint64_t c1=run(0x400); int len=lastn; printf("t1 f5(3,4) -> g6 -> kadd: result %d (234), cycles %llu, %d instructions\n",w(0x21010),(unsigned long long)c1,len);
  uint64_t c3=run(0x480), c4=run(0x4C0); printf("t3 leaf in an overlay %llu, in the base %llu: an overlay call costs %lld more\n",(unsigned long long)c3,(unsigned long long)c4,(long long)(c3-c4));
  int wrong=0; sw(0x21002,0); hits=0;
  for(int at=0;at<len-1;at++){ sw(0x21010,0); run(0x400,at); wrong+=w(0x21010)!=234; }
  printf("t1 with an interrupt at each of %d instructions, whose handler calls overlay 6: taken %d, counted %d, wrong results %d\n",len-1,hits,w(0x21002),wrong);
}

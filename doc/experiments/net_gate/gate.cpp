// Experiment for doc/net_supervisor.md: network code in system segment 2, kernel in segment 0, one stack page mapped in both.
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
// physical pages: 10 kernel text, 20 kernel data, 2F u page, 30 net text, 40 net data, 50 user data
static const char*KERN=R"(
 NONSEG
 ORG %0100
kscall: ld r4,2(r15)      ! func (offset in segment 2)
 ld r2,4(r15)             ! nbytes
 ldctl r3,fcw
 push @r15,r14
 push @r15,r3
 ld r14,r15
 sub r15,r2
 srl r2,#1
 jr z,ks1
 ld r5,r15
 lda r6,10(r14)
 ldir @r5,@r6,r2
ks1: push @r15,#%0080     ! sret in the network segment
 ldl rr6,#%02000060
 ld r5,r3
 set r5,#15
 ldctl fcw,r5
 SEG
 jp @rr6                  ! to ngate in the network segment
 NONSEG
 ORG %0180
kret: SEG
 ldctl fcw,r5
 NONSEG
 ld r15,r14
 pop r3,@r15
 ldctl fcw,r3
 pop r14,@r15
 ret
 ORG %0200                ! kernel function called from the network: kadd(a,b)
kadd: ld r2,2(r15)
 add r2,4(r15)
 ld %1000,r2              ! kernel data
 ret
 ORG %0240                ! landing pad for SKcall: r3 = FCW, r4 = function
kland: SEG
 ldctl fcw,r3
 NONSEG
 jp @r4
 ORG %0260                ! return of a kernel function to the network
ksret: ldctl r5,fcw
 ld r4,r5
 set r4,#15
 ldl rr6,#%02000100
 ldctl fcw,r4
 SEG
 jp @rr6
 NONSEG
 ORG %0300                ! interrupt handler (segmented, as entered): counts in kernel data, returns
 SEG
vih: push @rr14,r1
 ld r1,<<0>>%1002
 inc r1,#1
 ld <<0>>%1002,r1
 pop r1,@rr14
 iret
 NONSEG
 ORG %0380                ! segment trap: count, keep the fault word and the segment of the saved PC
 SEG
seg: push @rr14,r0
 sin r0,%0000
 ld <<0>>%1022,r0
 ld r0,<<0>>%1020
 inc r0,#1
 ld <<0>>%1020,r0
 ld r0,rr14(#6)
 ld <<0>>%1024,r0
 pop r0,@rr14
 iret
 NONSEG
 ORG %0700                ! tests 7, 8: network function that violates the mapping
t7: push @r15,#0
 push @r15,#%0400
 call kscall
 inc r15,#4
 halt
 ORG %0720
t8: push @r15,#0
 push @r15,#%0420
 call kscall
 inc r15,#4
 halt
 ORG %0400                ! test 1: KScall(func, 4, 3, 4)
t1: push @r15,#4
 push @r15,#3
 push @r15,#4
 push @r15,#%0200
 call kscall
 inc r15,#8
 ld %1010,r2
 halt
 ORG %0440                ! plain call with the same arguments
t2: push @r15,#4
 push @r15,#3
 call kadd
 inc r15,#4
 halt
 ORG %0480                ! test 3: network function that calls the kernel
t3: push @r15,#0
 push @r15,#%0300
 call kscall
 inc r15,#4
 ld %1012,r2
 halt
 ORG %0500                ! rewrite 15 I and 15 D entries of segment 0 from a table (design by table reload), r5 table
t4: ldctl r0,fcw
 ld r3,#%C000
 ldctl fcw,r3
 SEG
 ldl rr4,#%00001800
 ldl rr2,#%40000000
 ld r1,#15
t4a: ld r6,@rr4
 ld @rr2,r6
 inc r5,#2
 add r3,#%1000
 djnz r1,t4a
 ldl rr2,#%40000800
 ld r1,#15
t4b: ld r6,@rr4
 ld @rr2,r6
 inc r5,#2
 add r3,#%1000
 djnz r1,t4b
 ldctl fcw,r0
 NONSEG
 halt
 ORG %0580                ! switch a kernel overlay of two pages (entries as constants in registers)
t5: ldctl r0,fcw
 ld r3,#%C000
 ld r5,%1800
 ld r6,%1802
 ldctl fcw,r3
 SEG
 ldl rr2,#%4000E800
 ld @rr2,r5
 ld r3,#%D800
 ld @rr2,r6
 ldctl fcw,r0
 NONSEG
 halt
 ORG %0600                ! user -> network copy, 512 words, segmented
t6: ldctl r0,fcw
 ld r3,#%C000
 ldctl fcw,r3
 SEG
 ldl rr4,#%02002000
 ldl rr6,#%01000000
 ld r1,#512
 ldir @rr4,@rr6,r1
 ldctl fcw,r0
 NONSEG
 halt
)";
static const char*NET=R"(
 NONSEG
 ORG %0060                ! landing pad of KScall: r3 = FCW, r4 = function
ngate: SEG
 ldctl fcw,r3
 NONSEG
 jp @r4
 ORG %0080
sret: ldctl r5,fcw
 ld r4,r5
 set r4,#15
 ldl rr6,#%00000180
 ldctl fcw,r4
 SEG
 jp @rr6
 NONSEG
 ORG %0100                ! return point of SKcall
skret: SEG
 ldctl fcw,r5
 NONSEG
 ld r15,r14
 pop r3,@r15
 ldctl fcw,r3
 pop r14,@r15
 ret
 ORG %0140
skcall: ld r4,2(r15)
 ld r2,4(r15)
 ldctl r3,fcw
 push @r15,r14
 push @r15,r3
 ld r14,r15
 sub r15,r2
 srl r2,#1
 jr z,sk1
 ld r5,r15
 lda r6,10(r14)
 ldir @r5,@r6,r2
sk1: push @r15,#%0260
 ldl rr6,#%00000240
 ld r5,r3
 set r5,#15
 ldctl fcw,r5
 SEG
 jp @rr6
 NONSEG
 ORG %0200                ! nadd(a,b)
nadd:
 ld r2,2(r15)
 add r2,4(r15)
 ld %1000,r2              ! network data, same offset as the kernel's
 ret
 ORG %0300                ! nfun(): SKcall(kadd, 4, 20, 22) + 1
nfun:
 push @r15,#22
 push @r15,#20
 push @r15,#4
 push @r15,#%0200
 call skcall
 inc r15,#8
 inc r2,#1
 ld %1004,r2
 ret
 ORG %0400                ! write to a read-only page
nro: ld r2,#%1234
 ld %3000,r2
 ld r2,#77
 ret
 ORG %0420                ! read from an invalid page
ninv: ld r2,%5000
 ld r2,#78
 ret
)";
static uint64_t run(uint16_t pc,uint16_t sp,bool vi=false,int at=0){ auto&u=em.u8001(); u.fcw=0x5000; u.pcSeg=0; u.pc=pc; u.R14[1]=0; u.R15[1]=sp; u.R14[0]=0x1234;
  u.setVI(false); auto rs=u.runState(); rs.halted=false; u.setRunState(rs); uint64_t c0=u.cycles; int n=0; bool set=false;
  while(!u.halted()&&n<20000){ if(vi&&!set&&u.pcSeg==2&&at--==0){u.setVI(true);set=true; u.step(); printf("   interrupt taken: saved seg %d pc %04X fcw %04X, now seg %d pc %04X\n",u.lastException().savedSeg,u.lastException().savedPc,u.lastException().oldFcw,u.pcSeg,u.pc); u.setVI(false); continue;}
    u.step(); n++; }
  if(u.R15[1]!=sp||u.R14[0]!=0x1234) printf("   BAD stack/frame pointer %04X %04X\n",u.R15[1],u.R14[0]);
  if(n>=20000)printf("   HANG seg %d pc %04X\n",u.pcSeg,u.pc); return u.cycles-c0; }
int main(int argc,char**argv){ bool bad=argc>1;    // counter-check: stack page of segment 2 mapped to another page
  if(getenv("NETZ")){ net=std::make_unique<emnetz::Schatten>(em,emnetz::Zeitoption::ausUmgebung()); net->beimEnde=[](const emnetz::Befunde&b){ printf("netlist model: %s\n",b.bericht().c_str()); }; }
  ops.attachToBus(bus); em.attachToBus(); em.powerOn();
  bus.ioWrite(0xAA,0xCF);bus.ioWrite(0xAA,0xFF);bus.ioWrite(0xAB,0xCF);bus.ioWrite(0xAB,0x80); bus.ioWrite(0xA9,0x30); bus.ioWrite(0xA9,0x28);
  cyc(St::Io,0,0x80,0x00C0);
  for(int s=0;s<16;s++)for(int p=0;p<16;p++){entry(false,s,p,0,0);entry(true,s,p,0,0);}
  entry(true,0,0,0x10,1); entry(false,0,1,0x21,3); entry(false,0,15,0x2F,3);
  entry(true,2,0,0x30,1); entry(false,2,1,0x41,3); entry(false,2,2,0x42,3); entry(false,2,15,bad?0x4F:0x2F,3); entry(false,1,0,0x50,3);
  entry(false,2,3,0x43,1);
  for(uint32_t a=0;a<0x1000;a+=2){sw(0x10000+a,0x7A00);sw(0x30000+a,0x7A00);}
  load(KERN,0x10000); load(NET,0x30000);
  sw(0x10002,0xC000);sw(0x10004,0);sw(0x10006,0x0400);
  sw(0x1003A,0xC000);sw(0x1003A,0xC000); sw(0x10022,0xC000);sw(0x10024,0);sw(0x10026,0x0380); // SEGT; VI: FCW at 3A, vector table from 3C
  for(int v=0;v<16;v++){}
  sw(0x1003C,0);sw(0x1003E,0x0300);
  for(int i=0;i<512;i++) sw(0x50000+2*i,i*7);
  sw(0x21002,0); sw(0x21000,0x5555); sw(0x41000,0x6666);
  for(int i=0;i<15;i++){ sw(0x21800+2*i, i==0?0:i==1?0x2103:0); sw(0x21800+2*(15+i), i==0?0x1001:0);} 
  cyc(St::SpecialIo,0,0,getenv("NOPROT")?0x10:0x50);     // MAPEN, PROTEN, context 0
  auto&u=em.u8001(); u.step(); u.psapSeg=0;u.psapOff=0;
  
  uint64_t c1=run(0x400,0xFE00); printf("t1 KScall(nadd,4,3,4): result %d, cycles %llu; net word %04X, kernel word %04X (untouched 5555)\n",w(0x21010),(unsigned long long)c1,w(0x41000),w(0x21000));
  uint64_t c2=run(0x440,0xFE00); printf("t2 plain call of the same function: cycles %llu -> gate costs %lld\n",(unsigned long long)c2,(long long)(c1-c2));
  uint64_t c3=run(0x480,0xFE00); printf("t3 KScall(nfun) with SKcall(kadd,4,20,22) inside: result %d, kernel word %d, cycles %llu\n",w(0x21012),w(0x21000),(unsigned long long)c3);
  for(int at=0;at<18;at++){ uint64_t c=run(0x480,0xFE00,true,at); if(w(0x21012)!=43) printf("   WRONG result %d\n",w(0x21012)); if(at==17)printf("t3 with an interrupt at 18 points in segment 2: handled %d, last run %llu cycles\n",w(0x21002),(unsigned long long)c);} 
  uint64_t c6=run(0x600,0xFE00); bool ok=true; for(int i=0;i<512;i++) ok&=w(0x42000+2*i)==i*7; printf("t6 copy of 1024 bytes user->network: cycles %llu, data %s\n",(unsigned long long)c6,ok?"right":"WRONG");
  uint64_t c5=run(0x580,0xFE00); printf("t5 rewrite 2 entries (overlay): cycles %llu\n",(unsigned long long)c5);
  uint64_t c4=run(0x500,0xFE00); printf("t4 rewrite 30 entries: cycles %llu\n",(unsigned long long)c4);
  sw(0x43000,0x7777); sw(0x21020,0);
  run(0x700,0xFE00); printf("t7 write to read-only page of segment 2: traps %d, fault word %04X, saved PC segment word %04X, memory %04X (7777 kept)\n",w(0x21020),w(0x21022),w(0x21024),w(0x43000));
  run(0x720,0xFE00); printf("t8 read of invalid page of segment 2: traps %d, fault word %04X, saved PC segment word %04X\n",w(0x21020),w(0x21022),w(0x21024));
  printf("SEGT %d\n",u.segtLine());
}

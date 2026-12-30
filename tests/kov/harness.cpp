// The return stack of the kernel overlays on the board model (tests/test_kernel_kov.py, plan M3.2): runs a small
// program that is linked with the kov, setjmp and longjmp of the kernel source.  Derived from
// doc/experiments/kernel_overlay/ovseg.cpp.  The emulator sources (a5120emu) are only read.
//
//   harness a.out KOVSP RESULT COUNT VIH ENTRY...
//
// a.out is an E831 program of `ld -i -k`; the numbers are addresses in hex: u.u_kovsp, the result word, the word
// that the interrupt handler counts, the handler, and the entries.  Every entry is run once alone and then once
// for each of its instructions with a vectored interrupt before that instruction.  One line per entry:
//   ENTRY result instructions taken counted wrong bad
#include <cstdio>
#include <cstdlib>
#include <vector>
#include "core/bus/k1520_bus.h"
#include "core/cards/em/em.h"
#include "core/cards/k3526/k3526.h"

using St = Z8kStatus;
static K1520Bus bus;
static K3526 ops;
static EM::Config cfg() { EM::Config c; c.variante = EM::Variante::EM1024; c.mapper = true; c.einschalt_saat = 4711; return c; }
static EM em(bus, cfg());

static void cyc(St st, uint8_t seg, uint16_t a, uint16_t v)
{
    Z8kBusCycle c;
    c.st = st; c.system = true; c.seg = seg; c.addr = a; c.word = true; c.read = false;
    em.u8001().write(c, v);
}
static void entry(bool i, unsigned seg, unsigned page, uint8_t phys, uint8_t prot)
{
    cyc(St::MemData, 64 + seg, (page << 12) | (i ? 0x800 : 0), (phys << 8) | prot);
}
static uint16_t w(uint32_t a) { return em.peek(a) << 8 | em.peek(a + 1); }
static void sw(uint32_t a, uint16_t v) { em.poke(a, v >> 8); em.poke(a + 1, v); }

static const uint32_t TEXT = 0x10000, DATA = 0x21000, UPAGE = 0x2F000;
static const uint16_t SP = 0xFE00, KRET = 0xF490;
static uint16_t kovsp, result, count, vih;
static int taken;

struct Run { uint16_t result; int instructions; bool bad; };

static Run run(uint16_t pc, int at, int limit = 20000)
{
    auto &u = em.u8001();
    u.fcw = 0x5000; u.pcSeg = 0; u.pc = pc; u.R14[1] = 0; u.R15[1] = SP; u.R14[0] = 0x1234;
    u.setVI(false);
    auto rs = u.runState(); rs.halted = false; u.setRunState(rs);
    sw(UPAGE + (kovsp & 0xFFF), KRET);
    sw(DATA + result, 0);
    int n = 0;
    while (!u.halted() && n < limit) {
        if (n == at) {
            u.setVI(true); u.step(); u.setVI(false);
            taken += u.pcSeg == 0 && u.pc >= vih && u.pc < vih + 0x40;
        } else
            u.step();
        n++;
    }
    bool bad = n >= limit || u.R15[1] != SP || u.R14[0] != 0x1234 || w(UPAGE + (kovsp & 0xFFF)) != KRET || u.pcSeg != 0;
    return { w(DATA + result), n, bad };
}

int main(int argc, char **argv)
{
    if (argc < 7) return 2;
    FILE *f = fopen(argv[1], "rb");
    if (!f) return 2;
    std::vector<uint8_t> image;
    for (int c; (c = fgetc(f)) != EOF;) image.push_back(c);
    fclose(f);
    auto word = [&](size_t a) { return unsigned(image.at(a) << 8 | image.at(a + 1)); };
    if (word(0) != 0xE831) return 2;
    unsigned text = word(2), data = word(4);
    unsigned ov[3] = { word(18), word(20), word(22) };
    size_t at = 16 + 32;
    auto number = [&](int k) { return uint16_t(strtoul(argv[k], nullptr, 16)); };
    kovsp = number(2); result = number(3); count = number(4); vih = number(5);

    ops.attachToBus(bus); em.attachToBus(); em.powerOn();
    bus.ioWrite(0xAA, 0xCF); bus.ioWrite(0xAA, 0xFF); bus.ioWrite(0xAB, 0xCF); bus.ioWrite(0xAB, 0x80);
    bus.ioWrite(0xA9, 0x30); bus.ioWrite(0xA9, 0x28);
    cyc(St::Io, 0, 0x80, 0x00C0);
    for (int s = 0; s < 16; s++)
        for (int p = 0; p < 16; p++) { entry(false, s, p, 0, 0); entry(true, s, p, 0, 0); }
    // base text and data are the same in the segments 0, 5, 6 and 7; the overlays follow the base
    unsigned base = text >> 12, page = TEXT >> 12;
    for (unsigned s : { 0, 5, 6, 7 }) {
        for (unsigned p = 0; p < base; p++) entry(true, s, p, page + p, 1);
        entry(false, s, 0, DATA >> 12, 3);
        entry(false, s, 15, UPAGE >> 12, 3);
    }
    for (unsigned a = 0; a < text; a++) em.poke(TEXT + a, image.at(at + a));
    at += text;
    unsigned next = page + base;
    for (int k = 0; k < 3; k++) {
        for (unsigned p = 0; p < (ov[k] >> 12); p++) entry(true, 5 + k, base + p, next + p, 1);
        for (unsigned a = 0; a < ov[k]; a++) em.poke((next << 12) + a, image.at(at + a));
        at += ov[k];
        next += ov[k] >> 12;
    }
    for (unsigned a = 0; a < 0x1000; a += 2) sw(DATA + a, 0);
    for (unsigned a = 0; a < data; a++) em.poke(DATA + a, image.at(at + a));
    // reset and vectored interrupt vectors: the first 256 bytes of the text are kept for them
    sw(TEXT + 2, 0xC000); sw(TEXT + 4, 0); sw(TEXT + 6, number(6));
    sw(TEXT + 0x3A, 0xC000); sw(TEXT + 0x3C, 0); sw(TEXT + 0x3E, vih);
    cyc(St::SpecialIo, 0, 0, 0x50);         // MAPEN, PROTEN, context 0
    auto &u = em.u8001(); u.step(); u.psapSeg = 0; u.psapOff = 0;

    for (int k = 6; k < argc; k++) {
        uint16_t pc = number(k);
        Run alone = run(pc, -1);
        int wrong = 0, bad = alone.bad;
        sw(DATA + count, 0);
        taken = 0;
        for (int i = 0; i < alone.instructions - 1; i++) {
            Run r = run(pc, i, 3 * alone.instructions + 100);    // a lost program does not end
            if (bad > 20) break;
            wrong += r.result != alone.result;
            bad += r.bad;
        }
        printf("%04X %u %d %d %u %d %d\n", pc, alone.result, alone.instructions, taken, w(DATA + count), wrong, bad);
    }
}

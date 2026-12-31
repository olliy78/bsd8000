// The linked kernel on the board model (tests/test_kernel_mch.py, plan M3.3): EM1024 with mapper, the pages as the
// boot program sets them, one page of a user program at segment 1.  The vectored interrupt comes as from the U880
// (status byte and vector written to the EM); the U880 side of console output is answered here.  The emulator
// sources (a5120emu) are only read.
//
//   harness unix SCENARIO-FILE
//
// Every line of the scenario file is one scenario.  Words of the line:
//   name=NAME  w=ADDR:VAL (data word)  b=ADDR:VAL  r=N:VAL (register)  text=ADDR:VAL (word of the base text)
//   user=ADDR:VAL (word of the user page)  pc=SEG:OFF  fcw=VAL  stop=SEG:OFF  irq=ADDR (function that must be
//   entered exactly once when an interrupt is raised)  level=ADDR (cpulvl, 0 at every interrupt)  out=ADDR (data
//   word to report)  sweep=0|1  map=ENTRY:WORD (ENTRY = segment<<8 | instruction<<4 | page)
//   pout=ADDR (physical word to report)
// The scenario runs once without an interrupt and then, with sweep=1, once for each of its instructions with the
// clock interrupt raised before that instruction.  Output: one line
//   NAME end instructions runs wrong lost nested maxret [out values] "console"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <vector>
#include "core/bus/k1520_bus.h"
#include "core/cards/em/em.h"
#include "core/cards/k3526/k3526.h"

using St = Z8kStatus;
static K1520Bus bus;
static K3526 ops;
static EM::Config cfg() { EM::Config c; c.variante = EM::Variante::EM1024; c.mapper = true; c.einschalt_saat = 4711; return c; }
static EM em(bus, cfg());

static const uint32_t DATA = 0, TEXT = 0x10000, UPAGE = 0x40000, USER = 0x41000;
static const uint16_t KRET = 0xF490, KRETEND = 0xF590;

static void cyc(St st, uint8_t seg, uint16_t a, uint16_t v)
{
    Z8kBusCycle c;
    c.st = st; c.system = true; c.seg = seg; c.addr = a; c.word = true; c.read = false;
    em.u8001().write(c, v);
}
static void entry(bool i, unsigned seg, unsigned page, unsigned phys, unsigned prot)
{
    cyc(St::MemData, 64 + seg, (page << 12) | (i ? 0x800 : 0), (phys << 8) | prot);
}
static uint16_t w(uint32_t a) { return em.peek(a) << 8 | em.peek(a + 1); }
static void sw(uint32_t a, uint16_t v) { em.poke(a, v >> 8); em.poke(a + 1, v); }
// a data address of the kernel: the u page is elsewhere
static uint32_t phys(uint16_t a) { return a >= 0xF000 ? UPAGE + (a & 0xFFF) : DATA + a; }

static std::vector<uint8_t> image;
static unsigned word_at(size_t a) { return image.at(a) << 8 | image.at(a + 1); }
static unsigned text, data_size, ov[3];

struct Pair { uint32_t a, b; };
struct Scenario {
    std::string name;
    std::vector<Pair> words, bytes, regs, texts, users;
    std::vector<uint16_t> outs;
    std::vector<uint32_t> pouts;
    std::vector<Pair> maps;
    Pair pc{0, 0}, stop{0, 0};
    uint16_t fcw = 0x4000, irq = 0, level = 0;
    bool sweep = false;
};

struct State {
    bool end = false;
    int instructions = 0, entered = 0, nested = 0, maxret = 0;
    std::vector<uint16_t> values;
    std::string console;
};

// the text once for each scenario, data, u page and user pages before each run
static void load_text(const Scenario &s)
{
    size_t at = 48;
    for (unsigned a = 0; a < text; a++) em.poke(TEXT + a, image.at(at + a));
    at += text;
    unsigned next = TEXT + text;
    for (int k = 0; k < 3; k++) {
        for (unsigned a = 0; a < ov[k]; a++) em.poke(next + a, image.at(at + a));
        at += ov[k];
        next += ov[k];
    }
    for (auto p : s.texts) sw(TEXT + p.a, p.b);
}

static void load(const Scenario &s)
{
    size_t at = 48 + text + ov[0] + ov[1] + ov[2];
    for (unsigned a = 0; a < 0x10000; a++) em.poke(DATA + a, 0);
    for (unsigned a = 0; a < 0x3000; a++) em.poke(UPAGE + a, 0);
    for (unsigned a = 0; a < data_size; a++) em.poke(DATA + a, image.at(at + a));
    for (auto p : s.users) sw(USER + p.a, p.b);
    for (auto p : s.words) sw(phys(p.a), p.b);
    for (auto p : s.bytes) em.poke(phys(p.a), p.b);
}

static void map()
{
    cyc(St::Io, 0, 0x80, 0x00C0);
    for (int s = 0; s < 16; s++)
        for (int p = 0; p < 16; p++) { entry(false, s, p, 0, 0); entry(true, s, p, 0, 0); }
    unsigned base = text >> 12, page = TEXT >> 12, next = page + base;
    for (unsigned s : { 0, 5, 6, 7 }) {
        for (unsigned p = 0; p < base; p++) entry(true, s, p, page + p, 1);
        for (unsigned p = 0; p < 11; p++) entry(false, s, p, p, 3);
        entry(false, s, 15, UPAGE >> 12, 3);
    }
    for (int k = 0; k < 3; k++) {
        for (unsigned p = 0; p < (ov[k] >> 12); p++) entry(true, 5 + k, base + p, next + p, 1);
        next += ov[k] >> 12;
    }
    for (int i = 0; i < 2; i++) {
        entry(i, 1, 0, USER >> 12, 3);
        entry(i, 1, 15, (USER >> 12) + 1, 3);
    }
}

static State run(const Scenario &s, int at, int limit)
{
    auto &u = em.u8001();
    load(s);
    map();                                              // a scenario may have changed it
    for (auto p : s.maps) entry((p.a >> 4) & 1, p.a >> 8, p.a & 15, p.b >> 8, p.b & 0xFF);
    u.setVI(false);
    for (int i = 0; i < 14; i++) u.Rg[i] = 0x1100 + i;
    u.R14[0] = 0; u.R14[1] = 0; u.R15[0] = 0xFF00; u.R15[1] = 0xFE00;
    for (auto p : s.regs) {
        if (p.a < 14) u.Rg[p.a] = p.b;
        else if (p.a == 14) u.R14[0] = p.b;
        else u.R15[1] = p.b;
    }
    u.fcw = s.fcw; u.pcSeg = s.pc.a; u.pc = s.pc.b; u.psapSeg = 0; u.psapOff = 0;
    auto rs = u.runState(); rs.halted = false; u.setRunState(rs);
    cyc(St::Io, 0, 0x80, 0x00C0);

    State r;
    bool was_in = false;
    for (int n = 0; n < limit; n++) {
        if (u.halted() || (s.stop.b && u.pcSeg == s.stop.a && u.pc == s.stop.b)) { r.end = true; break; }
        if (n == at) { bus.ioWrite(0xAC, 1); bus.ioWrite(0xAD, 0x02); }
        u.step();
        r.instructions++;
        if (u.pcSeg == 0 && s.irq && u.pc == s.irq && !was_in) r.entered++;
        was_in = u.pcSeg == 0 && u.pc == s.irq;
        // the entry of the handler: the level of the interrupted program
        static uint16_t vih;
        vih = w(TEXT + 0x3E);
        if (u.pcSeg == 0 && u.pc == vih && s.level && w(phys(s.level)) != 0) r.nested++;
        // the mailbox: the U880 takes the message at once
        uint16_t m = w(DATA + 6);
        if (m) {
            if (em.peek(DATA + m) == 4 && (em.peek(DATA + m + 2) & 0x7F) == 1) {
                uint16_t a = w(DATA + m + 6), c = w(DATA + m + 8);
                for (unsigned i = 0; i < c && i < 64; i++) r.console += char(em.peek(DATA + uint16_t(a + i)));
            }
            em.poke(DATA + m + 3, 1);
            sw(DATA + 6, 0);
        }
    }
    for (uint16_t a = KRET; a < KRETEND; a += 2)
        if (w(phys(a))) r.maxret = (a - KRET) / 4 + 1;
    for (int i = 0; i < 14; i++) r.values.push_back(u.Rg[i]);
    r.values.push_back(u.R14[0]); r.values.push_back(u.R15[0]); r.values.push_back(u.R15[1]);
    r.values.push_back(u.pc); r.values.push_back(u.pcSeg); r.values.push_back(u.fcw & 0xF800);
    for (auto a : s.outs) r.values.push_back(w(phys(a)));
    for (auto a : s.pouts) r.values.push_back(w(a));
    return r;
}

static Pair pair(const std::string &v)
{
    size_t c = v.find(':');
    return { uint32_t(strtoul(v.c_str(), nullptr, 16)), c == std::string::npos ? 0 : uint32_t(strtoul(v.c_str() + c + 1, nullptr, 16)) };
}

int main(int argc, char **argv)
{
    if (argc != 3) return 2;
    std::ifstream f(argv[1], std::ios::binary);
    image.assign(std::istreambuf_iterator<char>(f), std::istreambuf_iterator<char>());
    if (image.size() < 48 || word_at(0) != 0xE831) return 2;
    text = word_at(2); data_size = word_at(4);
    for (int k = 0; k < 3; k++) ov[k] = word_at(18 + 2 * k);

    ops.attachToBus(bus); em.attachToBus(); em.powerOn();
    bus.ioWrite(0xAA, 0xCF); bus.ioWrite(0xAA, 0xFF); bus.ioWrite(0xAB, 0xCF); bus.ioWrite(0xAB, 0x80);
    bus.ioWrite(0xA9, 0x30); bus.ioWrite(0xA9, 0x28);
    map();
    cyc(St::SpecialIo, 0, 0, 0x50);
    em.u8001().step();

    std::ifstream scenarios(argv[2]);
    std::string line;
    while (std::getline(scenarios, line)) {
        std::istringstream in(line);
        Scenario s;
        std::string word;
        while (in >> word) {
            size_t e = word.find('=');
            std::string k = word.substr(0, e), v = word.substr(e + 1);
            if (k == "name") s.name = v;
            else if (k == "w") s.words.push_back(pair(v));
            else if (k == "b") s.bytes.push_back(pair(v));
            else if (k == "r") s.regs.push_back(pair(v));
            else if (k == "text") s.texts.push_back(pair(v));
            else if (k == "user") s.users.push_back(pair(v));
            else if (k == "pc") s.pc = pair(v);
            else if (k == "stop") s.stop = pair(v);
            else if (k == "fcw") s.fcw = pair(v).a;
            else if (k == "irq") s.irq = pair(v).a;
            else if (k == "level") s.level = pair(v).a;
            else if (k == "out") s.outs.push_back(pair(v).a);
            else if (k == "pout") s.pouts.push_back(pair(v).a);
            else if (k == "map") s.maps.push_back(pair(v));
            else if (k == "sweep") s.sweep = v == "1";
        }
        load_text(s);
        State alone = run(s, -1, 100000);
        int runs = 0, wrong = 0, lost = 0, nested = alone.nested, maxret = alone.maxret;
        if (s.sweep && alone.end) {
            for (int i = 0; i < alone.instructions && wrong + lost < 20; i++) {
                State r = run(s, i, 3 * alone.instructions + 20000);
                runs++;
                bool differs = !r.end || r.values != alone.values || r.console != alone.console;
                if (differs && !wrong && getenv("HARNESS_DEBUG")) {
                    fprintf(stderr, "%s at %d: end %d steps %d", s.name.c_str(), i, r.end, r.instructions);
                    for (size_t k = 0; k < r.values.size(); k++)
                        if (r.values[k] != alone.values[k]) fprintf(stderr, " v%zu %04X/%04X", k, r.values[k], alone.values[k]);
                    fprintf(stderr, " \"%s\"\n", r.console.c_str());
                }
                wrong += differs;
                lost += r.entered != 1;
                nested += r.nested;
                if (r.maxret > maxret) maxret = r.maxret;
            }
        }
        printf("%s %d %d %d %d %d %d %d", s.name.c_str(), alone.end, alone.instructions, runs, wrong, lost, nested, maxret);
        for (auto v : alone.values) printf(" %04X", v);
        printf(" \"");
        for (char c : alone.console) if (c == '\n') printf("\\n"); else if (c == '\r') printf("\\r"); else putchar(c);
        printf("\"\n");
        fflush(stdout);
    }
}

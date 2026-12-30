// z8kflow FILE: for every even offset of the big endian code in FILE, decode the instruction that begins there and
// print "address length kind always target" (all decimal but the kind).  Kind: C call of an address (call, calr),
// I call through a register or an indexed address, J jump to an address (jp, jr, djnz), N jump through a register
// or an index, R return, O any other instruction, X no instruction.  `always' is 1 when the instruction never falls
// through.  The decoder is that of the emulator project (core/primitives/z8000); tools/ovcheck.py follows the flow.
#include "core/primitives/z8000/z8k_codec.h"

#include <cstdio>
#include <cstring>
#include <vector>

int main(int argc, char** argv)
{
    if (argc != 2) return 2;
    std::FILE* f = std::fopen(argv[1], "rb");
    if (!f) { std::perror(argv[1]); return 2; }
    std::vector<uint16_t> code;
    for (int hi; (hi = std::fgetc(f)) != EOF;) {
        int lo = std::fgetc(f);
        code.push_back(uint16_t(hi << 8 | (lo == EOF ? 0 : lo)));
    }
    std::fclose(f);
    for (size_t at = 0; at < code.size(); ++at) {
        z8k::Decoded d;
        auto fetch = [&](int i) { return at + i < code.size() ? code[at + i] : uint16_t(0); };
        unsigned here = unsigned(2 * at);
        if (!z8k::decode(fetch, false, d)) { std::printf("%u 2 X 0 0\n", here); continue; }
        char kind = 'O';
        int always = 0;
        unsigned target = 0;
        const char* mn = d.insn->mn;
        const z8k::Operand* dest = nullptr;
        const z8k::Operand* cc = nullptr;
        for (int i = 0; i < d.nops; ++i) {
            if (d.op[i].kind == z8k::Kind::CC) cc = &d.op[i];
            else dest = &d.op[i];
        }
        bool call = !std::strcmp(mn, "CALL") || !std::strcmp(mn, "CALR");
        bool jump = !std::strcmp(mn, "JP") || !std::strcmp(mn, "JR") || !std::strcmp(mn, "DJNZ") ||
                    !std::strcmp(mn, "DBJNZ");
        if ((call || jump) && dest) {
            if (dest->kind == z8k::Kind::DA) target = dest->value;
            else if (dest->kind == z8k::Kind::IR || dest->kind == z8k::Kind::X) kind = call ? 'I' : 'N';
            else target = (here + d.bytes() + dest->disp) & 0xffff;
            if (kind == 'O') kind = call ? 'C' : 'J';
            if (jump && cc && cc->value == 8) always = 1;
        } else if (!std::strcmp(mn, "RET") || !std::strcmp(mn, "IRET")) {
            kind = 'R';
            always = !cc || cc->value == 8;
        }
        std::printf("%u %d %c %d %u\n", here, d.bytes(), kind, always, target);
    }
    return 0;
}

#!/bin/sh
# builds ovseg.cpp against the emulator sources (K1520EMU, read only); run: NETZ=1 [EM_NETZ_ZEIT=lang,mhz=8] ./ovseg [bad]
E=${K1520EMU:-$(cd "$(dirname "$0")/../../../../a5120emu" && pwd)}; cd "$(dirname "$0")" || exit 1
g++ -std=c++20 -O1 -I$E ovseg.cpp $E/core/cards/em_netz/adapter.cpp $E/core/cards/em_netz/adapter_zeit.cpp $E/core/cards/em_netz/schatten.cpp $E/build/libk1520_em_netz.a $E/core/cards/em/*.cpp $E/core/cards/k3526/*.cpp $E/core/primitives/z8000.cpp $E/core/primitives/z80_*.cpp $E/core/bus/*.cpp $E/core/logger.cpp -o ovseg

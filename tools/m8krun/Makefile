# m8krun, copied from mutos8k-plus tools/m8krun.  EMU = the emulator project that has the Z8000 core (default: $K1520EMU,
# else ../../../a5120emu).  Built by m8krun.py.  fptest of the original is not copied (it compares against the MUTOS kernel).
EMU ?= $(if $(K1520EMU),$(K1520EMU),../../../a5120emu)
BUILD ?= ../../work/m8krun
CXX ?= g++
CXXFLAGS = -std=c++17 -O3 -Wall -Wextra -Wno-unused-parameter -isystem $(EMU) -I.
OBJS = $(addprefix $(BUILD)/,main.o cpu.o mem.o exec.o sys.o fs.o tty.o fp.o z8000.o \
       bsd_sys.o bsd_fs.o bsd_proc.o bsd_sig.o bsd_tty.o)

all: $(BUILD)/m8krun

$(BUILD)/m8krun: $(OBJS)
	$(CXX) $(CXXFLAGS) -o $@ $(OBJS) -pthread

$(BUILD)/%.o: %.cpp m8krun.h bsd.h bsd_shared.h fp.h | $(BUILD)
	$(CXX) $(CXXFLAGS) -c -o $@ $<

$(BUILD)/z8000.o: $(EMU)/core/primitives/z8000.cpp | $(BUILD)
	$(CXX) $(CXXFLAGS) -c -o $@ $<

$(BUILD):
	mkdir -p $@

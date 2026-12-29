"""Size probe of the 2.11BSD network code for the Z8001 (doc/net_supervisor.md, section 2).  Uses tools/kprobe.py.
Compiles with -DINET -DSUPERVISOR, NLOOP 1, NSL 1, in the way Make.nsunix does for `net`; nothing is linked.
  python3 -I doc/experiments/net_gate/netprobe.py [-O]"""
import os, re, shutil, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "tools"))
import ircode, kprobe, tc
SRC = kprobe.SYS
COPY = os.path.join(tc.WORK, "netsys16")
GROUPS = (("sockets", ["sys/" + n for n in ("sys_net.c", "sys_socket.c", "uipc_domain.c", "uipc_mbuf.c", "uipc_socket.c", "uipc_socket2.c")]),
          ("AF_UNIX", ["sys/uipc_proto.c", "sys/uipc_usrreq.c"]),
          ("net", ["net/" + n for n in ("af.c", "if.c", "if_loop.c", "raw_cb.c", "raw_usrreq.c", "route.c")]),
          ("SLIP", ["net/if_sl.c"]),
          ("netinet", ["netinet/" + n for n in ("in.c", "in_pcb.c", "in_proto.c", "ip_icmp.c", "ip_input.c", "ip_output.c", "raw_ip.c",
           "tcp_debug.c", "tcp_input.c", "tcp_output.c", "tcp_subr.c", "tcp_timer.c", "tcp_usrreq.c", "udp_usrreq.c")]),
          ("ethernet (not needed)", ["netinet/if_ether.c"]), ("checksum", ["pdp/in_cksum.c"]))
KERNELSIDE = ["sys/uipc_syscalls.c", "sys/tty_conf.c"]
def main():
    opt = "-O" in sys.argv
    if not os.path.isdir(COPY):
        shutil.copytree(SRC, COPY, symlinks=True)
        for n, v in (("loop.h", "#define NLOOP\t1\n"), ("sl.h", "#define NSL\t1\n")):
            with open(os.path.join(COPY, "GENERIC", n), "w") as f: f.write(v)
        # the 16 bit variants of the network headers (byte order stays big endian: ip.h and tcp.h are not touched)
        for n in ("netinet/ip_var.h", "h/mbuf.h", "h/socketvar.h", "net/if.h", "netinet/in_systm.h", "sys/uipc_mbuf.c"):
            p = os.path.join(COPY, n); s = open(p, encoding="latin-1").read(); os.chmod(p, 0o644)
            s = re.sub(r"(?m)^#ifndef\s+pdp11", "#ifdef vax", re.sub(r"(?m)^#ifdef\s+pdp11", "#ifndef vax", s))
            with open(p, "w", encoding="latin-1") as f: f.write(s)
    kprobe.SYS, kprobe.CONFIG, kprobe.WORK = COPY, os.path.join(COPY, "GENERIC"), os.path.join(tc.WORK, "netprobe16-O" if opt else "netprobe16")
    tools = kprobe.toolset()
    allc = {}; tot = [0, 0, 0]
    def group(name, files, defines, total=True):
        kprobe.preprocess.__defaults__ = (defines,)
        good, bad = kprobe.run(files, opt, 3, tools)
        s = [0, 0, 0]
        for n, r in sorted(good.items()):
            print("  %-24s %6d %5d %6d" % (n, r["text"], r["data"], r["bss"]), {k: v for k, v in r["common"].items() if v > 100})
            for i, k in enumerate(("text", "data", "bss")): s[i] += r[k]
            if total:
                for k, v in r["common"].items(): allc[k] = max(allc.get(k, 0), v)
        for n, e in bad.items(): print("  FAILED", n, str(e)[:900])
        print("%-26s %6d %5d %6d" % (name, *s))
        if total:
            for i in range(3): tot[i] += s[i]
    netdef = kprobe.DEFINES + ("INET", "SUPERVISOR")
    for name, files in GROUPS: group(name, files, netdef, "not needed" not in name)
    print("network without ethernet: text %d data %d bss %d common %d" % (*tot, sum(allc.values())))
    print(sorted(allc.items(), key=lambda x: -x[1])[:20])
    group("kernel side", KERNELSIDE, kprobe.DEFINES + ("INET",), False)
main()

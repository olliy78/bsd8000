/* inet and ns conversions and the byte order functions (plan M1.6); the host builds the same file. */
#include <stdio.h>
#include <sys/types.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#ifdef HOSTTEST
#include <stdint.h>
typedef uint32_t u32;
#else
typedef u_long u32;
extern u_long inet_addr(), inet_network(), inet_netof(), inet_lnaof();
#endif

/* what both libraries accept or refuse alike: the parsers of 4.3BSD take more than today's */
static char *text[] = { "1.2.3.4", "127.0.0.1", "10.1", "192.168.1", "0x7f.1", "012.0.0.1", "0", "a.b.c.d",
    "128.32.0.1", "224.0.0.9", "172.16.254.3" };

int
main()
{
	int i;
	struct in_addr in;
	u32 v;

	for (i = 0; i < sizeof text / sizeof text[0]; i++) {
		v = inet_addr(text[i]);
		printf("addr %d %lx", i, (unsigned long)(u32)ntohl(v));
		printf(" network %lx", (unsigned long)(u32)inet_network(text[i]));
		if (v != (u32)-1) {
			in.s_addr = v;
			printf(" ntoa %s netof %lx lnaof %lx", inet_ntoa(in), (unsigned long)(u32)inet_netof(in),
			    (unsigned long)(u32)inet_lnaof(in));
		}
		printf("\n");
	}
	for (i = 0; i < 4; i++) {
		in = inet_makeaddr(i == 3 ? 192 * 65536L + 2 : (long)(i * 63 + 1), (long)(i * 1000 + 7));
		printf("make %s\n", inet_ntoa(in));
	}
	printf("order %d %d %d %d\n", htons(0x1234) == 0x1234, ntohs(1) == 1, (u32)htonl(0x12345678L) == 0x12345678L,
	    (u32)ntohl(1L) == 1);
	printf("end\n");
	return (0);
}

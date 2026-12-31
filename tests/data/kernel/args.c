/* what exec gave: arguments, environment, zero BSS */
#include "t.h"

char	bss[3000];
int	initialized = 12345;

main(argc, argv, envp)
char **argv, **envp;
{
	int i;

	printf("argc %d", argc);
	for (i = 0; i < argc; i++)
		printf(" [%s]", argv[i]);
	printf(" env %s data %d bss %ld\n", envp[0] ? envp[0] : "-", initialized, notzero(bss, sizeof bss));
	fflush(stdout);
	exit(argc);
}

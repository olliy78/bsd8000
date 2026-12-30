/*
 * execv(name, argv) (pdp/sys/execv.s).
 */
extern char **environ;

execv(name, argv)
char *name, **argv;
{
	return (execve(name, argv, environ));
}

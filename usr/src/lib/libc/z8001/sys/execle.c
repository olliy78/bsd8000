/*
 * execle(name, arg0, ..., 0, envp) (pdp/sys/execle.s): the environment follows the null pointer.
 */
execle(name, args)
char *name, *args;
{
	register char **p;

	for (p = &args; *p++;)
		;
	return (execve(name, &args, (char **)*p));
}

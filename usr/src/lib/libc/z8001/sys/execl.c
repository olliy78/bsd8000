/*
 * execl(name, arg0, ..., 0) (pdp/sys/execl.s): the arguments lie one behind the other on the stack.
 */
extern char **environ;

execl(name, args)
char *name, *args;
{
	return (execve(name, &args, environ));
}

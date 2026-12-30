/*
 * depth N: N nested calls through thunks (main -> ra -> rb -> rc -> ra ...).
 */
int ra();

main(argc, argv)
	char **argv;
{
	int n;

	n = atoi(argv[1]);
	write(1, "start\n", 6);
	printf("sum %d\n", ra(n - 1));
	exit(0);
}

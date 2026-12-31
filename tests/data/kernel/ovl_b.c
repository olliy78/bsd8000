#include "t.h"

extern	int caught;

b_one(i)
{
	return (2 * i + 2);
}

b_catch(sig)
{
	if (b_one(sig) == 2 * SIGINT + 2)
		caught++;
	signal(SIGINT, b_catch);
}

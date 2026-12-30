#if	!defined(lint) && defined(DOSCCS)
static char sccsid[] = "@(#)stak.c	4.3 (2.11BSD) 2026/5/11";
#endif

/*
 * UNIX shell
 *
 * S. R. Bourne
 * Bell Telephone Laboratories
 */

#include	"defs.h"
#include	"brkincr.h"

STKPTR		stakbot=nullstr;

/* ========	storage allocation	======== */

STKPTR	getstak(asize)
	INT		asize;
{	/* allocate requested stack */
	REG STKPTR	oldstak;
	REG INT		size;

	size=round(asize,BYTESPERWORD);
	oldstak=stakbot;
	staktop = stakbot += size;
#ifdef z8001
	needbrk(stakbot);
#endif
	return(oldstak);
}

#ifdef z8001
/*
 * The Bourne shell writes above its break and lets the SIGSEGV handler (fault.c) get the memory: the
 * faulting instruction runs again.  The Z8001 cannot restart an instruction, so the break is kept
 * BRKRSRV bytes above every place the shell starts to write at, and items without a limit are
 * checked while they grow (chkstak).
 */
needbrk(top)
	STKPTR		top;
{
	WHILE brkend<top ORF (unsigned)(brkend-top)<BRKRSRV
	DO IF setbrk(BRKMAX) == -1 THEN error(nospace); FI
	OD
}
#endif

STKPTR	locstak()
{	/* set up stack for local use
	 * should be followed by `endstak'
	 */
#ifdef z8001
	needbrk(stakbot);
#endif
	IF brkend-stakbot<BRKINCR
	THEN	setbrk(brkincr);
		IF brkincr < BRKMAX
		THEN	brkincr += 256;
		FI
	FI
	return(stakbot);
}

STKPTR	savstak()
{
	assert(staktop==stakbot);
	return(stakbot);
}

STKPTR	endstak(argp)
	REG STRING	argp;
{	/* tidy up after `locstak' */
	REG STKPTR	oldstak;
	*argp++=0;
	oldstak=stakbot; stakbot=staktop=round(argp,BYTESPERWORD);
#ifdef z8001
	needbrk(stakbot);
#endif
	return(oldstak);
}

VOID	tdystak(x)
	REG STKPTR 	x;
{
	/* try to bring stack back to x */
	WHILE ADR(stakbsy)>ADR(x)
	DO free(stakbsy);
	   stakbsy = stakbsy->word;
	OD
	staktop=stakbot=max(ADR(x),ADR(stakbas));
	rmtemp(x);
}

stakchk()
{
#ifdef z8001
	IF (unsigned)(brkend-staktop)>BRKRSRV+BRKINCR+BRKINCR
#else
	IF (brkend-stakbas)>BRKINCR+BRKINCR
#endif
	THEN	setbrk(-BRKINCR);
	FI
}

STKPTR	cpystak(x)
	STKPTR		x;
{
#ifdef z8001
	needbrk(stakbot+length(x));
#endif
	return(endstak(movstr(x,locstak())));
}

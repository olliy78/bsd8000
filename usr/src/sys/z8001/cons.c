/*
 * BSD 8000: the console, one line, in the place of sys/pdp/cons.c.  The U880 has the console
 * (doc/mailbox.md): a key is a vectored interrupt with the character in the status byte; output is
 * a message of class 4, unit 0.  Both messages of the output are polled (no vector): a message with
 * a vector is only finished when the level is low enough and no other vector is pending, so printf
 * at level 7 could wait for ever for the console.  cnxint is called by the clock when the message of
 * the tty is done.
 */

#include "param.h"
#include "conf.h"
#include "user.h"
#include "proc.h"
#include "ioctl.h"
#include "tty.h"
#include "systm.h"
#include "cn.h"
#include "../machine/mbx.h"

#define	MBWAIT	200000L			/* loops: the U880 does not answer */

int	nkl11 = NKL;			/* for pstat */
struct	tty cons[NKL];
int	cnstart();

/*
 * Hand a message to the U880: wait until it has taken the one before (it clears the word 0006),
 * write the address, pulse INT-16.  Callers hold the level above that of the console.
 */
mbsend(m)
	register struct mbx *m;
{
	register long t = MBWAIT;

	while (*(struct mbx *volatile *)MB_PTR != 0 && --t > 0)
		;
	*(struct mbx *volatile *)MB_PTR = m;
	intr16();
}

/* wait until the U880 is done with a message; -> 0 when it does not answer */
mbwait(m)
	register struct mbx *m;
{
	register long t = MBWAIT;

	while (((volatile struct mbx *)m)->mb_stat == 0)
		if (--t <= 0)
			return (0);
	return (1);
}

/* n bytes at buf to the screen */
static
cnsend(m, buf, n)
	register struct mbx *m;
	char *buf;
	int n;
{
	m->mb_cmd = MB_TTY;
	m->mb_unit = 0;
	m->mb_stat = 0;
	m->mb_seg = 0;
	m->mb_addr = buf;
	m->mb_cnt = n;
	m->mb_dir = MB_POLL | MB_WRITE;
	mbsend(m);
}

/*ARGSUSED*/
cnopen(dev, flag)
	dev_t dev;
{
	register struct tty *tp;
	register int d;

	d = minor(dev);
	if (d >= NKL)
		return (ENXIO);
	tp = &cons[d];
	tp->t_oproc = cnstart;
	if ((tp->t_state&TS_ISOPEN) == 0) {
		ttychars(tp);
		tp->t_state = TS_ISOPEN|TS_CARR_ON;
		tp->t_flags = ANYP|ECHO|XTABS|CRMOD;
	}
	if (tp->t_state&TS_XCLUDE && u.u_uid != 0)
		return (EBUSY);
	return ((*linesw[tp->t_line].l_open)(dev, tp));
}

/*ARGSUSED*/
cnclose(dev, flag)
	dev_t dev;
{
	register struct tty *tp = &cons[minor(dev)];

	(*linesw[tp->t_line].l_close)(tp, flag);
	ttyclose(tp);
	return(0);
}

/* a key: the character came with the interrupt */
cnrint(dev, c)
	dev_t dev;
	int c;
{
	register struct tty *tp = &cons[minor(dev)];

	(*linesw[tp->t_line].l_rint)(c, tp);
}

/* the message of the tty is done */
cnxint(dev)
	dev_t dev;
{
	register struct tty *tp = &cons[minor(dev)];

	tp->t_state &= ~TS_BUSY;
	(*linesw[tp->t_line].l_start)(tp);
}

cnstart(tp)
	register struct tty *tp;
{
	register int c, n, s;

	s = spltty();
	if (tp->t_state & (TS_TIMEOUT|TS_BUSY|TS_TTSTOP))
		goto out;
	ttyowake(tp);
	for (n = 0; n < CNBUFSZ && tp->t_outq.c_cc != 0; n++) {
		c = getc(&tp->t_outq);
		if (!(tp->t_flags & (RAW|LITOUT)))
			c &= 0177;
		cnobuf[n] = c;
	}
	if (n == 0)
		goto out;
	tp->t_state |= TS_BUSY;
	cnsend(&cnmsg, cnobuf, n);
out:
	splx(s);
}

/* called by the clock: the output of the tty that the U880 has finished */
cnpoll()
{
	if ((cons[0].t_state & TS_BUSY) && ((volatile struct mbx *)MB_CNMSG)->mb_stat != 0)
		cnxint(makedev(0, 0));
}

/*
 * Polled output for printf and panic, at any level.  The U880 has one descriptor for the console:
 * a message of the tty that is still under way has to be finished first.
 */
cnputc(c)
	char c;
{
	register int s, n;

	if (c == 0)
		return;
	s = splhigh();
	if (cons[0].t_state & TS_BUSY)
		(void) mbwait(&cnmsg);
	putbuf[0] = c;
	n = 1;
	if (c == '\n')
		putbuf[n++] = '\r';
	cnsend(&putmsg, putbuf, n);
	(void) mbwait(&putmsg);
	splx(s);
}

/*ARGSUSED*/
cnread(dev, uio, flag)
	dev_t dev;
	struct uio *uio;
	int flag;
{
	register struct tty *tp = &cons[minor(dev)];

	return ((*linesw[tp->t_line].l_read)(tp, uio, flag));
}

/*ARGSUSED*/
cnwrite(dev, uio, flag)
	dev_t dev;
	struct uio *uio;
	int flag;
{
	register struct tty *tp = &cons[minor(dev)];

	return ((*linesw[tp->t_line].l_write)(tp, uio, flag));
}

/*ARGSUSED*/
cnioctl(dev, cmd, addr, flag)
	dev_t dev;
	register u_int cmd;
	caddr_t addr;
{
	register struct tty *tp = &cons[minor(dev)];
	register int error;

	error = (*linesw[tp->t_line].l_ioctl)(tp, cmd, addr, flag);
	if (error >= 0)
		return (error);
	error = ttioctl(tp, cmd, addr, flag);
	if (error < 0)
		error = ENOTTY;
	return (error);
}

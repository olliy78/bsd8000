# a session of a single user: many commands together (tests/test_commands_session.py)
PATH=/bin:/usr/bin:/usr/ucb:/sbin:/usr/sbin:/etc; export PATH
cd /w
echo "== setup"
mkdir project project/src project/doc
cd project
pwd
cat >src/words <<!
pear 3
apple 12
fig 5
apple 1
cherry 20
!
cp src/words doc/words.bak
ls src doc
echo "== text"
sort src/words
sort +1nr src/words | head -3
sed 's/ .*//' src/words | sort | uniq -c
grep -c apple src/words
egrep '^(f|p)' src/words
wc src/words
tail -2 src/words
tr a-z A-Z <src/words | sed -n '2p'
total=0
for n in `sed 's/.* //' src/words`; do total=`expr $total + $n`; done
echo total $total
echo "== compare"
cmp src/words doc/words.bak && echo same
sed 's/fig/kiwi/' src/words >doc/words.new
diff src/words doc/words.new
echo status $?
echo "== files"
ln src/words src/again
ls -l src | sed -n '2,$p' | wc -l
mv doc/words.new doc/words
rm doc/words.bak
chmod 444 doc/words
test -f doc/words -a ! -x doc/words && echo plain
find . -type f -name 'w*' -print | sort
du -a . | wc -l
dd if=src/words of=copy bs=16 2>/dev/null; cmp copy src/words && echo copied
touch doc/a_note_with_a_name_longer_than_fourteen_characters
ls doc
echo "== make"
cat >makefile <<'!'
report: src/words
	sort src/words | tee report >/dev/null
!
make
make
head -1 report
echo "== loop"
i=0
while [ $i -lt 30 ]; do echo line $i; i=`expr $i + 1`; done >many
wc -l many
tail -3 many | od -c | head -1
case `basename /w/project/many` in m*) echo matched;; *) echo missed;; esac
echo "== jobs"
(sleep 1; echo from the job) >job.out &
echo waiting
wait
cat job.out
trap 'echo leaving' 0
ed - many <<'!'
1,28d
1,$p
q
!
cd /w
rm -r project
ls
echo "== done"

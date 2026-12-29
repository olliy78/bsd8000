# gate_all.cpp (built like gate.cpp, see build.sh) from gate.cpp: segment numbers of network and user as arguments (GSEG=n)
s=open('gate.cpp').read()
def r(a,b,n=1):
    global s
    assert s.count(a)==n,(a,s.count(a)); s=s.replace(a,b)
r('static void load(const char*src,uint32_t phys){ auto r=z8k::assemble(src);','''static unsigned NS=2,US=1;
static std::string sub(std::string t){ char b[20]; auto rep=[&](const std::string&f,const std::string&g){ size_t p=0; while((p=t.find(f,p))!=std::string::npos){t.replace(p,f.size(),g);p+=g.size();} };
 for(const char*o:{"0060","0100","2000"}){ snprintf(b,20,"#%%%02X00%s",NS,o); rep(std::string("#%0200")+o,b);} snprintf(b,20,"#%%%02X000000",US); rep("#%01000000",b); return t; }
static void load(const char*src0,uint32_t phys){ std::string t=sub(src0); auto r=z8k::assemble(t.c_str());''')
r('u.pcSeg==2','u.pcSeg==NS')
r('entry(true,2,','entry(true,NS,'); s=s.replace('entry(false,2,','entry(false,NS,'); r('entry(false,1,0,','entry(false,US,0,')
r('int main(int argc,char**argv){','int main(int argc,char**argv){ if(getenv("GSEG")){NS=atoi(getenv("GSEG")); US=NS==15?1:NS+1;}')
open('gate_all.cpp','w').write(s)

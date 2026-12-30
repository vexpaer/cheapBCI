// Two outside routing layers, unbroken In1 return, split low-impedance In2.
// All distances on a 0.1 mm grid. DRC in KiCad is the acceptance test.
#include <bits/stdc++.h>
using namespace std;
constexpr int X=500,Y=450,N=X*Y,T=2*N;
int W,H;
struct Pad {string net,ref;double x,y,w,h;bool hole;int q;};
vector<Pad> pads;
map<string,vector<int>> nodes;
map<string,vector<pair<int,double>>> wires;
map<string,vector<int>> trees;
string nameOf;
int xof(int p){return p%X;}
int yof(int p){return p%N/X;}
double dd(int a,int b){return hypot(xof(a)-xof(b),yof(a)-yof(b));}
int d[8]={1,X,-1,-X,X+1,X-1,-X+1,-X-1};
int prevp[T],costs[T],last[T],stamp,term[T],seen[T];
bool ban[T],novia[N]; double tr;
void block(double x,double y,double w,double h,bool same,bool hole,int z,bool via,bool copper,double r){
 int rx=ceil(w+r+8),ry=ceil(h+r+8);
 for(int j=max(0,(int)y-ry);j<=min(H,(int)y+ry);++j)
 for(int i=max(0,(int)x-rx);i<=min(W,(int)x+rx);++i){
  double a=max(0.,abs(i-x)-w),b=max(0.,abs(j-y)-h);
  double ds=a*a+b*b;int q=j*X+i;
  double req=tr/2+r+1.71;
  if(!same && ds<req*req){
   if(!z||hole)ban[q]=1;
   if(z||hole)ban[q+N]=1;
  }
  double vr=2.75+r+1.72;
  if(same)vr=via?8.2:(copper?0:3.25);
  if(ds<vr*vr)novia[q]=1;
 }
}
void setup(const string& n,double width){
 nameOf=n;tr=width*10;memset(ban,0,sizeof(ban));memset(novia,0,sizeof(novia));
 for(auto &a:pads){
  double ex=a.ref[0]=='H'?6:0;
  block(a.x,a.y,a.w+ex,a.h+ex,a.net==n,a.hole,0,false,false,0);
 }
 for(auto &[k,v]:wires) for(auto [q,r]:v){
  if(k==n && r!=2.75)continue;
  block(xof(q),yof(q),0,0,k==n,r==2.75,q/N,r==2.75,true,r);
 }
}
bool plane(int p){
 double x=xof(p)*.1,y=yof(p)*.1;
 if(nameOf=="GND")return true;
 double border=y<18?22.65:y<22.3?40.65-y:y<27.2?18.4:8.2;
 if(nameOf=="AV5")return x<border-.9 && (y<26.5||x<7.35);
 if(nameOf=="V33")return x>border+.9 && (y>27.95||x>19.25);
 return false;
}
struct Step{int score,c,p,dir;bool operator<(const Step& o)const{return score!=o.score?score>o.score:c<o.c;}};
void output(int a,int b,bool via=false){
 cout<<nameOf<<' '<<(via?'V':a<N?'F':'B')<<' '<<xof(a)*.1<<' '<<yof(a)*.1<<' '<<xof(b)*.1<<' '<<yof(b)*.1<<' '<<tr/10<<'\n';
}
bool route(int start,bool power){
 auto &tree=trees[nameOf];++stamp;
 if(ban[start])return false;
 int x0=W,y0=H,x1=0,y1=0;
 for(int t:tree){term[t]=stamp;x0=min(x0,xof(t));y0=min(y0,yof(t));x1=max(x1,xof(t));y1=max(y1,yof(t));}
 priority_queue<Step> pq;
 pq.push({0,0,start,-1});last[start]=stamp;costs[start]=0;prevp[start]=-1;
 int goal=-1,best=INT_MAX;bool newVia=false;
 while(!pq.empty()){
  auto [score,c,p,dir]=pq.top();pq.pop();
  if(score>=best)break;
  if(seen[p]==stamp)continue;
  seen[p]=stamp;
  if(term[p]==stamp){goal=p;newVia=false;break;}
  if(power&&!novia[p]&&plane(p)&&c+145<best){
     goal=p;best=c+145;newVia=true;
  }
  for(int j=0;j<(power?8:9);++j){
   int q=j==8?(p<N?p+N:p-N):p+d[j];int x=xof(q),y=yof(q);
   if(min({x,y,W-x,H-y})<max(8.,tr*.5+5.1)||ban[q]||seen[q]==stamp)continue;
   if(j==8&&novia[p%N])continue;
   int nc=c+(j==8?435:(j>=4?14:10))+(dir>=0&&dir!=j&&dir!=8&&j!=8?33:0);
   if(j!=8&&q>=N) nc+=2;
   if(last[q]==stamp&&nc>=costs[q])continue;
   int dx=max({x0-x,0,x-x1}),dy=max({y0-y,0,y-y1});
   int h=power?0:10*max(dx,dy)+4*min(dx,dy);
   last[q]=stamp;costs[q]=nc;prevp[q]=p;pq.push({nc+h,nc,q,j});
  }
 }
 if(goal==-1)return false;
 auto &wv=wires[nameOf];int a=goal;
 if(newVia){output(a,a,true);wv.push_back({a,2.75});}
 for(int p=goal;p!=-1;p=prevp[p]){
  tree.push_back(p);wv.push_back({p,tr/2});int q=prevp[p];if(q==-1)break;
  if(abs(p-q)==N){wv.push_back({p%N,2.75});output(p,q,true);a=q;}
  else if(prevp[q]==-1||prevp[q]-q!=q-p){output(a,q);a=q;}
 }
 return true;
}
int fails;
void run(string n,double width=.16,bool power=false){
 auto &pins=nodes[n]; if(pins.empty()||n=="block")return;
 vector<int>todo=pins;auto &tree=trees[n];
 if(!power&&tree.empty()){tree.push_back(pads[todo[0]].q);todo.erase(todo.begin());}
 while(!todo.empty()){
   int idx=0;double best=1e9;
   if(!power)for(int i=0;i<(int)todo.size();i++)for(int q:tree){
    double dist=dd(pads[todo[i]].q,q);
    if(dist<best){best=dist;idx=i;}
   }
   auto pad=pads[todo[idx]];todo.erase(todo.begin()+idx);
   if(power&&pad.hole){tree.push_back(pad.q);continue;}
   bool ok=false;
   for(double w:{width,.24,.16}){
    if(w>width)continue;
    setup(n,w);
    if(route(pad.q,power)){ok=true;break;}
    if(w==.16)break;
   }
   if(!ok){cerr<<"unrouted "<<n<<" "<<pad.ref<<"\n";fails++;}
 }
}
int main(int argc,char**argv){
 cin>>W>>H;W*=10;H*=10;
 Pad a;
 while(cin>>a.net>>a.ref>>a.x>>a.y>>a.w>>a.h>>a.hole){
  a.x*=10;a.y*=10;a.w*=5;a.h*=5;
  a.q=round(a.x)+round(a.y)*X;nodes[a.net].push_back(pads.size());pads.push_back(a);
 }
 set<string> done;
 auto go=[&](string n,double w=.16,bool power=false){if(done.insert(n).second)run(n,w,power);};
 go("L1",.28);go("L2",.28);go("SW",.45);go("VA",.2);go("FB");
 for(int i=1;i<=8;i++){go("LIM"+to_string(i));go("E"+to_string(i));go("CH"+to_string(i));}
 for(auto s:{"LIM_REF","LIM_BIAS","E_REF","E_BIAS","BINV","BIAS","VC1","VC2","VC3","VC4","VREF","BYP"})go(s,.18);
 go("BOOST",.3);go("BUF");go("RIN");
 // Wide, direct VBAT trunk on the connector side.
 nameOf="VBAT";tr=6;
 auto pt=[](int x,int y){return y*X+x;};
 auto fixed=[&](int a,int b){
   output(a,b);int ds=(b>a?1:-1)*(xof(a)==xof(b)?X:1);
   for(int i=a;;i+=ds){trees[nameOf].push_back(i);wires[nameOf].push_back({i,tr/2});if(i==b)break;}
 };
 fixed(pt(180,367),pt(180,387));fixed(pt(180,387),pt(335,387));fixed(pt(335,387),pt(335,367));
 go("VBAT",.48);
 for(auto n:{"PTX","PRX","ROOT"}){
   int x=n==string("PTX")?140:n==string("PRX")?130:150;
   nameOf=n;tr=1.6;int q=pt(x,379);
   fixed(pt(x,367),q);output(q,q,true);wires[n].push_back({q,2.75});trees[n].push_back(q+N);
 }

 vector<string> order={"GP2","GP3","GP1","GP4","GND","V33","AV5","DRDY_N","RESET_N","MISO","SCLK","ROOT","REF","MOSI","CLK","START","CS_N","FCLK","FSTART","PTX","PRX","CTX","CRX","CHILD_N","TXD","RXD","BOOT","EN"};
 int seed=argc>1?atoi(argv[1]):26;
 if(seed){
   mt19937 rng(seed);
   shuffle(order.begin()+7,order.begin()+17,rng);
   shuffle(order.begin()+17,order.begin()+24,rng);
 }
 for(auto s:order){
  if(s=="GND")go(s,.23,true);else if(s=="V33")go(s,.26,true);else if(s=="AV5")go(s,.22,true);else go(s);
 }
 for(auto &[n,v]:nodes)if(v.size()>1 && n!="block")go(n);
 cerr<<fails<<" failed connections\n";
 return fails?1:0;
}

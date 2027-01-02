// Two outside routing layers, unbroken In1 return, unbroken In2 3V3.
// All distances on a 0.1 mm grid. DRC in KiCad is the acceptance test.
#include <bits/stdc++.h>
using namespace std;
constexpr int X=520,Y=510,N=X*Y,T=2*N;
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
  double ex=a.ref[0]=='H'?6:(a.ref[0]=='F'?5:0);
  block(a.x,a.y,a.w+ex,a.h+ex,a.net==n,a.hole,0,false,false,0);
 }
 for(auto &[k,v]:wires) for(auto [q,r]:v){
  if(k==n && r!=2.75)continue;
  block(xof(q),yof(q),0,0,k==n,r==2.75,q/N,r==2.75,true,r);
 }
}
bool plane(int p){return nameOf=="GND"||nameOf=="V33";}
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
  if(power&&!novia[p%N]&&plane(p)&&c+145<best){
     goal=p;best=c+145;newVia=true;
  }
  for(int j=0;j<(power?8:9);++j){
   int q=j==8?(p<N?p+N:p-N):p+d[j];int x=xof(q),y=yof(q);
   if(min({x,y,W-x,H-y})<max(8.,tr*.5+5.1)||ban[q]||seen[q]==stamp)continue;
   if(j==8&&novia[p%N])continue;
   if(nameOf=="SCLK"&&(x<227||y>234||y<100||x>346))continue;
   if(x<224 && y>=92 && y<=303 && (nameOf=="SCLK"||nameOf=="CLK"||nameOf=="FCLK"||nameOf=="MISO"||nameOf=="MOSI"||nameOf=="PTX"||nameOf=="PR_IN"||nameOf=="ST_IN"||nameOf=="START"||nameOf=="CTX"||nameOf=="CR_IN"))continue;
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
   if((n=="VBAT"&&pad.ref=="U4:5")||((power||n=="VBAT")&&pad.hole)){tree.push_back(pad.q);continue;}
   bool ok=false;
   for(double w:{width,.24,.16}){
    if(w>width || (n=="VBAT"&&w<.32))continue;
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
 // Explicit paths in 0.1 mm. Load before optional escapes.
 auto fix=[&](string n,double width,initializer_list<pair<int,int>> pts,bool back=false){
    nameOf=n;tr=width*10;int p=-1;
    for(auto [x,y]:pts){
        int q=x+y*X+(back?N:0);
        if(p>=0){
            output(p,q);int dx=x-xof(p),dy=y-yof(p);
            assert(!dx||!dy||abs(dx)==abs(dy));
            int delta=(dx>0)-(dx<0)+X*((dy>0)-(dy<0));
            for(;p!=q;p+=delta){wires[n].push_back({p,tr/2});trees[n].push_back(p);}
        }
        p=q;
    }
    wires[n].push_back({p,tr/2});trees[n].push_back(p);
 };
 auto via=[&](string n,int x,int y){
    nameOf=n;int q=y*X+x;output(q,q,true);
    wires[n].push_back({q,2.75});trees[n].push_back(q);trees[n].push_back(q+N);
 };
 // VSON EP, pin 3 and control ground. No open holes in solder paste.
 fix("GND",.55,{{327,358},{369,358}});
 for(int x:{327,369})via("GND",x,358);
 fix("GND",.28,{{348,344},{348,358}});
 fix("GND",.24,{{353,372},{353,358}});
 for(int x:{359,375,391})fix("GND",.44,{{x,117},{x,150}});
 for(int y:{117,150}){
    fix("GND",.44,{{348,y},{402,y}});
    via("GND",348,y);via("GND",402,y);
 }
 fix("GND",.44,{{359,134},{391,134}});
 fix("L1",.32,{{343,344},{343,336},{336,329}});
 fix("L2",.32,{{353,344},{353,336},{360,329}});
 fix("SW",.55,{{111,346},{131,346},{131,314}});
 fix("FB",.22,{{134,365},{137,365},{147,375},{147,403},{163,403}});
 fix("V33",.34,{{358,344},{367,344},{370,347},{400,347}});
 fix("VBAT",.94,{{224,20},{224,46},{237,59},{322,59}},true);
 fix("VBAT",1.65,{{322,59},{399,59},{419,79},{419,342}},true);
 fix("VBAT",.94,{{419,342},{419,373},{386,406},{277,406},{277,470}},true);
 fix("VBAT",.94,{{190,406},{272,406},{277,411}},true);
 fix("VBAT",.62,{{303,347},{303,406}},true);
 fix("VBAT",.62,{{303,347},{329,347},{332,344}});
 fix("VBAT",.34,{{332,344},{338,344}});
 via("VBAT",303,347);via("VBAT",312,335);
 fix("VBAT",.5,{{312,335},{312,347}});
 fix("VBAT",.5,{{312,335},{312,347},{303,347}},true);
 fix("VBAT",.48,{{156,365},{156,346},{178,346},{190,346}});
 fix("VBAT",.55,{{190,346},{190,406}},true);via("VBAT",190,346);
 // Type C crossovers and VBUS. Pair stays on top over In1; VBUS clears shell slots by >0.9 mm.
 fix("USB_P",.2,{{390,241},{390,247},{404,261},{432,261}});
 fix("USB_P",.2,{{419,261},{419,268},{422,271},{432,271}});
 fix("USB_N",.2,{{375,241},{375,244},{407,276},{444,276},{444,266},{432,266}});
 fix("VBUS",.33,{{432,293},{438,293},{449,282},{449,254},{439,244},{432,244}});
 fix("VBUS",.33,{{449,282},{462,295},{462,323},{480,341}});

 for(string n:{"L1","L2","SW","FB","USB_P","USB_N"})done.insert(n);
 via("GND",172,236);
 fix("GND",.18,{{172,236},{172,251}});
 via("V33",380,336);via("V33",390,336);
 fix("V33",.5,{{380,347},{380,336},{390,336},{390,347}});
 fix("CLK",.16,{{294,38},{283,38}});via("CLK",283,38);
 fix("CLK",.16,{{283,38},{240,38},{238,40}},true);via("CLK",238,40);fix("CLK",.16,{{238,40},{247,40}});
 go("CLK_IN");go("ST_IN");go("DM",.2);go("DP",.2);go("VA",.2);
 fix("GND",.24,{{436,365},{458,365},{458,372}});
 fix("GND",.25,{{436,365},{433,365},{429,369}});via("GND",429,369);fix("GND",.25,{{458,372},{458,377},{461,380}});via("GND",461,380);
 fix("CELL",.62,{{135,429},{135,423},{145,413},{260,413},{277,430},{290,430}});via("CELL",290,430);fix("CELL",.62,{{290,430},{406,430},{420,416}},true);via("CELL",420,416);fix("CELL",.62,{{420,416},{420,360}});
 fix("CELL",.36,{{420,360},{436,360},{436,355}});
 fix("LOCAL",.34,{{465,355},{465,360},{474,360}});
 fix("LOCAL",.46,{{474,360},{474,395},{461,408}});
 fix("LOCAL",.26,{{461,408},{447,408}});
 fix("VBUS",.22,{{299,387},{299,422}});via("VBUS",299,422);
 fix("VBUS",.22,{{299,422},{402,422},{438,386},{438,372}},true);via("VBUS",438,372);fix("VBUS",.23,{{438,372},{443,372}});
 fix("VBUS",.33,{{470,331},{458,343}});via("VBUS",463,344);fix("VBUS",.22,{{458,343},{462,343},{463,344}});fix("VBUS",.22,{{463,344},{438,369},{438,372}},true);
 fix("GND",.28,{{432,301},{432,311}});
 fix("HOLD",.16,{{448,372},{448,377},{445,380},{428,380}});via("HOLD",428,380);fix("HOLD",.16,{{428,380},{392,416},{310,416}},true);via("HOLD",310,416);
 fix("PGOOD_N",.16,{{453,387},{464,387},{469,382},{469,287},{454,272}},true);
 via("VBAT",395,401);fix("VBAT",.58,{{395,401},{393,399}},true);fix("VBAT",.56,{{395,401},{395,403},{417,425},{423,425},{429,419},{429,403}});
 fix("VBAT",.34,{{429,403},{446,403}});
 fix("GND",.17,{{444,397},{449,397},{449,391},{446,391},{446,397}});via("GND",446,390);
 fix("GND",.25,{{488,397},{488,413}});via("GND",488,405);
 // Paired current vias on the switched rail, pack entry and Q1 source.
 via("VBAT",386,406);fix("VBAT",.58,{{386,406},{392,406},{395,403}});
 via("CELL",300,430);fix("CELL",.62,{{290,430},{300,430}});
 fix("BATN",.76,{{155,429},{190,429},{192,431}});
 for(int x:{206,216}){via("GND",x,429);fix("GND",.42,{{x,429},{x,422}});}
 go("SLEW");go("UV");go("OV");go("REV");go("GATE");go("CC1");go("CC2");go("ISET");go("TMR");go("TS");go("ILIM");fix("PGOOD_N",.16,{{453,372},{453,387}});via("PGOOD_N",453,387);go("HOLD");go("VBUS",.33);go("CELL",.48);go("LOCAL",.46);go("BATN",.6);
 for(int i=1;i<=8;i++){go("LIM"+to_string(i));go("E"+to_string(i));go("CH"+to_string(i));}
 for(auto s:{"LIM_REF","LIM_BIAS","E_REF","E_BIAS","BINV","BIAS","VC1","VC2","VC3","VC4","VREF","BYP"})go(s,.18);
 go("BOOST",.3);go("BUF");go("RIN");go("REF",.18);
 go("VBAT",.34);
 go("GP1");go("GP2");go("GP3");go("GP4");
 fix("V33",.18,{{358,372},{362,372},{368,378},{387,378},{390,375},{390,347}});
 go("AV5",.22);go("V33",.28,true);go("START");
 vector<string> order={"GP2","GP3","GP1","GP4","GND","V33","AV5","DRDY_N","RESET_N","MISO","SCLK","ROOT","MOSI","CLK","START","CS_N","FCLK","FSTART","PTX","PRX","CTX","CRX","CHILD_N","PR_IN","CR_IN","CLK_IN","ST_IN","TOP","PGOOD_N","BOOT","EN","REFEN"};
 int seed=argc>1?atoi(argv[1]):7;
 if(seed){
   mt19937 rng(seed);
   shuffle(order.begin()+7,order.begin()+16,rng);
   shuffle(order.begin()+16,order.begin()+29,rng);
 }
 for(auto s:order){
  if(s=="GND")go(s,.23,true);else go(s);
 }
 for(auto &[n,v]:nodes)if(v.size()>1 && n!="block")go(n);
 cerr<<fails<<" failed connections\n";
 return fails?1:0;
}

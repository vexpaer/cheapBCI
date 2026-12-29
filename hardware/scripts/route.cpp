// Two outer copper layers. Reroute contested nets with increasing local costs.
// Input geometry in mm. Raster step 125 um, 0.18/0.32 mm traces, 0.60 mm vias.
#include <algorithm>
#include <array>
#include <cmath>
#include <iostream>
#include <map>
#include <queue>
#include <vector>
using namespace std;
constexpr int scale = 8, INF = 100000000;
constexpr double radius[] = {.09,.16,.30};
int X, Y, N;
struct Cell { int fixed=0, load=0, history=0; };
vector<Cell> grid[5]; // signal F/B, power F/B, via
vector<int> drilled, distTo, prevPt;
int x(int p){return (p%N)/Y;}
int y(int p){return p%Y;}
int layer(int p){return p/N;}
int point(double a,double b,int l){return l*N+int(round(a*scale))*Y+int(round(b*scale));}
int kind(int t,int l){return t==2 ? 4 : 2*t+l;}
int man(int a,int b){return abs(x(a)-x(b))+abs(y(a)-y(b));}
struct Job {int start,end; bool plane; int left,top,right,bottom;};
struct Net {
    int id, type, via_cost=220;
    vector<Job> jobs;
    vector<vector<int>> paths;
    vector<int> holes;
};
map<int,Net> nets;

void block(int l,double x1,double y1,double x2,double y2,int owner,double r) {
    for(int a=max(0,int((x1-1-r)*scale));a<=min(X-1,int((x2+1+r)*scale));a++)
    for(int b=max(0,int((y1-1-r)*scale));b<=min(Y-1,int((y2+1+r)*scale));b++){
        double d=hypot(max({0.,x1-double(a)/scale,double(a)/scale-x2}),
                       max({0.,y1-double(b)/scale,double(b)/scale-y2}))-r;
        for(int t=0;t<3;t++) if(d<radius[t]+.16){
            auto &f=grid[kind(t,l)][a*Y+b].fixed;
            // Block even same-net via holes at exposed pads.
            if((t==2 && d<.32) || (f && f!=owner)) f=-1;
            else f=owner;
        }
    }
}

struct Offset {int target, delta;};
vector<Offset> stencil[5];
void initStencil(){
    for(int k=0;k<5;k++) for(int h=0;h<5;h++){
        if(k!=4 && h!=4 && k%2!=h%2) continue;
        for(int a=-7;a<=7;a++) for(int b=-7;b<=7;b++)
            if(hypot(a,b)<scale*(radius[k/2]+radius[h/2]+.16))
                stencil[k].push_back({h,a*Y+b});
    }
}
void stamp(const Net &net,int delta){
    auto emit=[&](int p,int k){
        for(auto o:stencil[k]){
            int i=p%N+o.delta;
            if(i>=0 && i<N) grid[o.target][i].load+=delta;
        }
    };
    for(auto &path:net.paths) for(int p:path) emit(p,kind(net.type,layer(p)));
    for(int p:net.holes) emit(p,4);
}
bool conflicts(const Net &net,bool penalize){
    bool clash=false;
    auto check=[&](int p,int k){
        auto &c=grid[k][p%N];
        if(c.load){
            clash=true;
            if(penalize) c.history+=k==4?120:25;
        }
    };
    for(auto &path:net.paths) for(int p:path) check(p,kind(net.type,layer(p)));
    for(int p:net.holes) check(p,4);
    return clash;
}

struct Visit {
    int score, cost, p;
    bool operator<(const Visit &b)const{
        if(score!=b.score) return score>b.score;
        if(cost!=b.cost) return cost<b.cost;
        return p>b.p;
    }
};
void route(Net &net, Job j, int penalty){
    priority_queue<Visit> q;
    vector<int> touched;
    auto offer=[&](int p,int cost,int from){
        if(distTo[p]<=cost) return;
        if(distTo[p]==INF) touched.push_back(p);
        distTo[p]=cost;
        prevPt[p]=from;
        int h=j.plane?0:man(p,j.end)*11+(layer(p)!=layer(j.end)?180:0);
        q.push({cost+h,cost,p});
    };
    auto price=[&](int p,int k){
        auto &c=grid[k][p%N];
        if(c.fixed && c.fixed!=net.id) return INF;
        return c.history + (c.load?penalty*(k==4?6:1):0);
    };
    offer(j.start,0,-1);
    int finish=-1,best=INF;
    bool newVia=false;
    while(!q.empty()){
        auto [score,cost,p]=q.top(); q.pop();
        if(score>=best) break;
        if(distTo[p]!=cost) continue;
        if(!j.plane && p==j.end){finish=p;break;}
        int a=x(p),b=y(p),l=layer(p),i=p%N;
        if(j.plane && a>=j.left && a<=j.right && b>=j.top && b<=j.bottom){
            int extra=drilled[i]==1?0:drilled[i]?INF:30+price(p,4);
            if(cost+extra<best){
                finish=p; best=cost+extra; newVia=extra>0;
            }
        }
        for(int d:{1,-1,Y,-Y}){
            int to=p+d;
            int turn=(prevPt[p]!=-1 && p-prevPt[p]!=d)?5:0;
            int step=10+turn+price(to,kind(net.type,l));
            if(step<INF) offer(to,cost+step,p);
        }
        if(!j.plane && !drilled[i]){
            int via=price(p,4);
            if(via<INF) offer((1-l)*N+i,cost+via+net.via_cost,p);
        }
    }
    if(finish<0){
        cerr<<"No path on net "<<net.id<<" from "<<x(j.start)<<","<<y(j.start)<<" to "<<x(j.end)<<","<<y(j.end)<<endl;
        exit(1);
    }
    auto hole=[&](int p){
        int i=p%N;
        net.holes.push_back(i);
        for(int a=-4;a<=4;a++) for(int b=-4;b<=4;b++)
            if(a*a+b*b<23) drilled[i+a*Y+b]=2;
        drilled[i]=1;
    };
    if(newVia) hole(finish);
    vector<int> path;
    for(int p=finish;p>=0;p=prevPt[p]){
        path.push_back(p);
        if(prevPt[p]>=0 && layer(prevPt[p])!=layer(p)) hole(p);
    }
    net.paths.push_back(move(path));
    for(int p:touched) distTo[p]=INF;
}
int main(){
    if(!(cin>>X>>Y)) return 1;
    N=X*Y;
    for(auto &g:grid) g.resize(N);
    drilled.resize(N);
    distTo.assign(N*2,INF); prevPt.resize(N*2);
    initStencil();
    for(int k=0;k<5;k++) for(int i=0;i<N;i++){
        if(min({x(i),y(i),X-1-x(i),Y-1-y(i)})<scale*(.35+radius[k/2])) grid[k][i].fixed=-1;
    }
    char op;
    while(cin>>op){
        double a,b,c,d,r; int id,l,m,t;
        if(op=='B'){
            cin>>l>>a>>b>>c>>d>>id>>r;
            block(l,a,b,c,d,id,r);
        }else{
            cin>>id>>t>>l>>a>>b>>m>>c>>d;
            auto &net=nets[id];
            net.id=id; net.type=t;
            // Prefer fewer transitions on USB. This is not an impedance solver.
            net.via_cost=(op=='U'?1200:220);
            Job j{point(a,b,l),point(c,d,max(m,0)),m<0,0,0,0,0};
            if(j.plane){
                double right,bottom; cin>>right>>bottom;
                j.left=ceil(scale*(c+.4));j.top=ceil(scale*(d+.4));
                j.right=floor(scale*(right-.4));j.bottom=floor(scale*(bottom-.4));
            }
            net.jobs.push_back(j);
        }
    }
    for(int iteration=0;iteration<100;iteration++){
        int count=0;
        for(auto &[id,net]:nets){
            stamp(net,-1);
            if(!iteration || conflicts(net,false)){
                net.paths.clear(); net.holes.clear();
                fill(drilled.begin(),drilled.end(),0);
                for(auto j:net.jobs) route(net,j,15+iteration*9);
            }
            stamp(net,1);
        }
        for(auto &[id,net]:nets){
            stamp(net,-1);
            if(conflicts(net,true)){
                ++count;
                if(iteration==99) cerr<<id<<" ";
            }
            stamp(net,1);
        }
        cerr<<"pass "<<iteration<<": "<<count<<" contested nets\n";
        if(!count) break;
        if(iteration==99) return 1;
    }
    for(auto &[id,net]:nets){
        for(auto &path:net.paths){
            int first=path[0];
            for(size_t i=1;i<path.size();i++){
                if(i+1<path.size() && path[i+1]-path[i]==path[i]-path[i-1]) continue;
                int p=path[i];
                if(layer(p)==layer(first)) cout<<"T "<<id<<" "<<layer(p)<<" "<<x(first)<<" "<<y(first)<<" "<<x(p)<<" "<<y(p)<<" "<<2*radius[net.type]<<"\n";
                first=p;
            }
        }
        for(int p:net.holes) cout<<"V "<<id<<" "<<x(p)<<" "<<y(p)<<"\n";
    }
}

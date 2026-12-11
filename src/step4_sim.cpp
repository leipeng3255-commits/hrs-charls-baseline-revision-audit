#include <Rcpp.h>
#include <random>
#include <array>
using namespace Rcpp;
namespace {
constexpr int months=144;
struct Counts {
  int deaths[2][months+1]={}; int size[2]={};
  void add(int x,int t){++size[x];if(t<=months)++deaths[x][t];}
  std::pair<double,double> fit() const {
    double beta=0,info=0;
    for(int iter=0;iter<12;++iter){
      int n0=size[0],n1=size[1];double score=0,hr=std::exp(beta);info=0;
      for(int t=1;t<=months;++t){
        const int a=deaths[0][t],b=deaths[1][t];
        if(a+b){double p=n1*hr/(n0+n1*hr);score+=b-(a+b)*p;info+=(a+b)*p*(1-p);}
        n0-=a;n1-=b;
      }
      if(info<=0)stop("Unidentified simulated Cox coefficient");
      double step=score/info;beta+=step;if(std::abs(step)<1e-9)break;
    }
    return {beta,1/std::sqrt(info)};
  }
};
}
// [[Rcpp::export]]
NumericMatrix simulate_cell(int N,int R,int seed,int dgm,double p0,double hr,
                            double rate1,double rate2,double severity,
                            double a01,double a10,double slope01,double slope10){
  std::mt19937_64 rng(seed);std::uniform_real_distribution<double> uniform(0.,1.);
  std::normal_distribution<double> normal;NumericMatrix draws(R,11);
  for(int rep=0;rep<R;++rep){
    Counts cnt[5];
    for(int j=0;j<N;++j){
      int x=uniform(rng)<p0;double u=dgm==3?normal(rng):0.;
      double e=-std::log1p(-uniform(rng))/((x?hr:1.)*std::exp(severity*u));
      double time=e<=rate1*24?e/rate1:24+(e-rate1*24)/rate2;
      int t=time>months?months+1:std::max(1,int(std::ceil(time)));
      bool eligible=dgm==1 || time>24;
      double prob=1./(1.+std::exp(-(x?a10+slope10*u:a01+slope01*u)));
      bool change=eligible&&uniform(rng)<prob;int harm=change?1-x:x;
      cnt[0].add(x,t);cnt[1].add(harm,t);cnt[2].add(x?1:harm,t);cnt[3].add(x?harm:0,t);if(!change)cnt[4].add(x,t);
    }
    auto ref=cnt[0].fit(),h=cnt[1].fit();double up=cnt[2].fit().first,dn=cnt[3].fit().first,ex=cnt[4].fit().first;
    double delta=h.first-ref.first;
    draws(rep,0)=std::exp(delta);draws(rep,1)=(up-ref.first+h.first-dn)/2;
    draws(rep,2)=(dn-ref.first+h.first-up)/2;draws(rep,3)=std::exp(ex-ref.first);
    draws(rep,4)=std::abs(h.first-std::log(hr))<=1.959963985*h.second;
    draws(rep,5)=delta>1e-10;draws(rep,6)=delta< -1e-10;
    draws(rep,7)=std::exp(h.first);draws(rep,8)=std::exp(ref.first);
    draws(rep,9)=std::abs(ref.first-std::log(hr))<=1.959963985*ref.second;
    draws(rep,10)=delta;
  }
  colnames(draws)=CharacterVector::create("RHR_harm","shapley01","shapley10","RHR_excl","coverage_true","over_freq","under_freq","HR_harm","HR_ref","coverage_ref","delta");
  return draws;
}

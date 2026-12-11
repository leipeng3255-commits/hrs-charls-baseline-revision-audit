#include <Rcpp.h>
using namespace Rcpp;
// Columns of xt are people. The first exposure coefficient is beta[0].
// [[Rcpp::export]]
List piece_eval(NumericVector theta, NumericMatrix xt, NumericMatrix left,
                NumericMatrix gap, IntegerVector kind, IntegerVector exactbin,
                NumericVector freq, bool information, bool scores) {
  const int p=xt.nrow(), k=left.nrow(), n=xt.ncol(), dim=p+k;
  NumericVector g(dim), rates(k);
  NumericMatrix I(dim,dim), U(scores?dim:0,scores?n:0);
  std::vector<double> a(k),prop(k),s(dim);
  for(int j=0;j<k;++j) rates[j]=std::exp(theta[p+j]);
  double ll=0.;
  for(int i=0;i<n;++i) {
    const double f=freq[i]; if(f==0) continue;
    const double* x=xt.begin()+i*p;
    double eta=0.; for(int j=0;j<p;++j) eta+=x[j]*theta[j];
    const double e=std::exp(eta); double H=0.,D=0.;
    for(int j=0;j<k;++j) {
      a[j]=left(j,i)*rates[j]*e; H+=a[j];
      prop[j]=gap(j,i)*rates[j]*e; D+=prop[j];
    }
    double obs=-H,q=0.,v=0.;
    const bool exact=kind[i]==1;
    if(exact) obs+=eta+theta[p+exactbin[i]];
    if(kind[i]==2) {
      if(!(D>0)||!R_finite(D))return List::create(_["ll"]=R_NegInf);
      obs+=std::log(-std::expm1(-D));q=D>700?0.:D/std::expm1(D);v=q*(q+D);
      for(int j=0;j<k;++j)prop[j]/=D;
    }
    ll+=f*obs;
    for(int j=0;j<p;++j)s[j]=(exact-H+q)*x[j];
    for(int j=0;j<k;++j)s[p+j]=(exact&&exactbin[i]==j)-a[j]+q*prop[j];
    for(int j=0;j<dim;++j){g[j]+=f*s[j];if(scores)U(j,i)=f*s[j];}
    if(!information)continue;
    const double bb=f*(H-q+v);
    for(int j=0;j<p;++j)for(int l=0;l<=j;++l)I(l,j)+=bb*x[l]*x[j];
    for(int j=0;j<k;++j) {
      const double ab=f*(a[j]+(v-q)*prop[j]);
      for(int l=0;l<p;++l)I(l,p+j)+=ab*x[l];
      I(p+j,p+j)+=f*(a[j]-q*prop[j]);
      for(int l=0;l<=j;++l)I(p+l,p+j)+=f*v*prop[j]*prop[l];
    }
  }
  for(int j=0;j<dim;++j)for(int l=0;l<j;++l)I(j,l)=I(l,j);
  return List::create(_["ll"]=ll,_["g"]=g,_["I"]=I,_["U"]=U);
}

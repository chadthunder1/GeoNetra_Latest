#include <openssl/hmac.h>
#define MBEDTLS_MD_SHA256 1
auto mbedtls_md_info_from_type(int){return EVP_sha256();}
int mbedtls_md_hmac(const EVP_MD*m,const uint8_t*k,size_t n,const uint8_t*d,size_t s,uint8_t*out){
 unsigned z;return HMAC(m,k,n,d,s,out,&z)?0:1;
}

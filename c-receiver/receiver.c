#define _POSIX_C_SOURCE 200809L
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <signal.h>
#include <errno.h>

#define MAGIC_NUM 0x5350 //"SP" in ASCII hex, for "ScrollPad"

typedef struct __attribute__((packed)){
    uint16_t magic;
    uint32_t seq;
    uint8_t flags;
    uint16_t dx;
    uint16_t dy;
    uint16_t checksum;
} ScrollPacket;

static volatile sig_atomic_t running=1;

static void handle_sigint(int sig){
    (void)sig; //unused parameter
    running=0;
}

static uint16_t compute_checksum(const uint8_t *data, size_t len){
    uint32_t sum=0;
    for(size_t i=0;i<len;i++){
        sum+=data[i];
    }
    return (uint16_t)(sum & 0xFFFFu);
}
int main(){
    const uint16_t PORT = 5005;
    //create UDP socket
    int sock=socket(AF_INET, SOCK_DGRAM,0);
    if(sock<0){
        perror("socket");
        return 1;
    }
    
    //bind the socket to a specific port 5005
    struct sockaddr_in addr;
    memset(&addr,0,sizeof(addr)); //(leaving garbage in the struct's padding bytes is a classic C bug)
    addr.sin_family=AF_INET;
    addr.sin_addr.s_addr=htonl(INADDR_ANY);
    addr.sin_port=htons(PORT);
    if(bind(sock,(struct sockaddr *)&addr,sizeof(addr))<0){
        perror("bind");
        close(sock);
        return 1;
    }

    struct sigaction sa;
    memset(&sa,0,sizeof(sa));
    sa.sa_handler=handle_sigint;
    sigaction(SIGINT,&sa,NULL);

    printf("Listening for incoming messages on port %d...\n",PORT);

    uint8_t buffer[1024];
    struct sockaddr_in src; //to capture who sent the packet

    uint32_t total_rx=0, valid_pkts=0;
    uint32_t bad_size=0, bad_magic=0, bad_checksum=0;
    uint32_t lost_pkts=0, reordered_pkts=0;
    int has_first=0;
    uint32_t expected_seq=0;

    while(running){
        socklen_t src_len=sizeof(src);
        ssize_t n=recvfrom(sock, buffer,sizeof(buffer)-1,0,(struct sockaddr *)&src,&src_len);
        //sizeof(buffer) -1 so there's room for a null terminator while we're still printing text.
        
        if(n<0){
            perror("recvfrom");
            break;
        }

        buffer[n]='\0'; //null terminate the received data
        char src_ip[INET_ADDRSTRLEN];
        inet_ntop(AF_INET,&src.sin_addr,src_ip,sizeof(src_ip));
       // printf("Received message from %s:%d: %s\n",src_ip,ntohs(src.sin_port),n)
        printf("Received message from %s:%d.\nLength: %zd bytes\n",src_ip,ntohs(src.sin_port),n);
        printf("Data: %s\n",(char *)buffer);
    }
    }
# Computer Networks - Transport Layer and IP Basics

## Layered models
The OSI model has seven layers: Physical, Data Link, Network, Transport, Session, Presentation and Application. The TCP/IP model used on the internet has four: Link, Internet, Transport and Application. Each layer adds its own header to the data (encapsulation). The unit is a segment at the transport layer, a packet at the network layer and a frame at the link layer.

## IP addressing
An IPv4 address is 32 bits, for example 192.168.1.10. In CIDR notation 10.0.0.0/24, the first 24 bits are the network part, leaving 256 addresses (254 usable hosts). IPv6 addresses are 128 bits. Private ranges (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16) are not routed on the public internet; NAT lets many private devices share one public IP.

## TCP vs UDP
TCP is connection-oriented and reliable: sequence numbers, acknowledgements and retransmission guarantee ordered delivery. UDP is connectionless with no delivery guarantee but lower overhead. TCP header: 20-60 bytes; UDP header: 8 bytes. TCP suits web, email and file transfer; UDP suits video calls, gaming and DNS.

## Three-way handshake
TCP opens a connection with SYN, SYN-ACK, ACK, and closes it with a four-step FIN/ACK exchange.

## Flow and congestion control
Flow control stops a fast sender overwhelming a slow receiver, using a sliding window advertised by the receiver. Congestion control protects the network: slow start doubles the congestion window each round trip until a threshold, then congestion avoidance grows it linearly. On packet loss the window is cut (AIMD - additive increase, multiplicative decrease).

## Ports and DNS
Well-known ports: 80 HTTP, 443 HTTPS, 22 SSH, 53 DNS, 25 SMTP. A TCP connection is identified by source IP, source port, destination IP and destination port. DNS turns names into IP addresses by querying root, then TLD, then authoritative servers; answers are cached for their TTL.

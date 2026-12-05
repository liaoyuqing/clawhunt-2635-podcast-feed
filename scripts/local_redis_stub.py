
"""本机 Redis 兼容端点：真 Redis 3.0 不支持 RESP3 HELLO，这里用 fakeredis 的
TcpFakeServer 在回环端口上提供 RESP 服务，模拟与 API 同机部署的 Redis。"""
import socket
import sys
import time

from fakeredis import TcpFakeServer

host, port = "127.0.0.1", 6380
server = TcpFakeServer((host, port), server_type="redis")
server.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
print("tcp-fake-redis listening on", host, port, flush=True)
server.serve_forever()

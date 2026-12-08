"""Estatisticas em tempo real: ponte entre o stream gRPC da Gateway e os WebSockets dos browsers.

    Gateway --(gRPC getStats, server streaming)--> StatsHub --(WebSocket)--> browsers
"""
import asyncio
import json
import threading
import time
from functools import lru_cache

import grpc
from fastapi import WebSocket
from google.protobuf import empty_pb2

from googol import googol_pb2_grpc
from web.services.gateway import default_address

RETRY_DELAY = 2   #segundos entre tentativas de ligacao a Gateway


def stats_to_dict(stats) -> dict:
    """Converte o StatsResponse (protobuf) no JSON que vai para o browser"""
    return {
        "online": True,
        "top_searches": list(stats.top_searches),
        "barrels": [{"name": b.name,
                     "index_size": b.index_size,
                     "avg_response_time": round(b.avg_response_time, 2)}   #decimas de segundo
                    for b in stats.barrels],
    }


class StatsHub:
    def __init__(self, stub_factory, retry_delay: float = RETRY_DELAY):
        self.stub_factory = stub_factory    #cria o stub gRPC
        self.retry_delay = retry_delay
        self.connected_clients = set()      #WebSockets dos browsers ligados
        self.lock = threading.Lock()
        self.latest = None                  #ultima mensagem enviada
        self.loop = None                    #event loop do FastAPI
        self.thread = None

    # Thread que le o stream da Gateway
    def start(self, loop):
        """Arranca a thread (so a primeira vez que um browser se liga)"""
        with self.lock:
            if self.thread is not None:
                return
            self.loop = loop
            self.thread = threading.Thread(target=self.run, name="StatsListener", daemon=True)
            self.thread.start()

    def run(self):
        stub = self.stub_factory()
        while True:
            try:
                for stats in stub.getStats(empty_pb2.Empty()):
                    self.publish(stats_to_dict(stats))
            except grpc.RpcError as e:
                print(f"StatsHub: Gateway indisponivel ({e.code()}), a tentar de novo...")
            self.publish({"online": False})
            time.sleep(self.retry_delay)

    def publish(self, message: dict):
        """Guarda a mensagem e envia-a a todos os browsers"""
        with self.lock:
            if message == self.latest:
                return
            self.latest = message
        coroutine = self.broadcast(json.dumps(message))
        try:
            asyncio.run_coroutine_threadsafe(coroutine, self.loop)
        except RuntimeError:
            coroutine.close()    #server web a terminar

    #WebSockets dos browsers 
    async def add_client(self, websocket: WebSocket):
        with self.lock:
            self.connected_clients.add(websocket)
            latest = self.latest
        if latest is not None:
            await websocket.send_text(json.dumps(latest))

    async def remove_client(self, websocket: WebSocket):
        with self.lock:
            self.connected_clients.discard(websocket)

    async def broadcast(self, message: str):
        with self.lock:
            clients = self.connected_clients.copy()
        for client in clients:
            try:
                await client.send_text(message)
            except Exception:
                await self.remove_client(client)


@lru_cache(maxsize=1)
def get_hub() -> StatsHub:
    """Dependencia do FastAPI (Depends). Os testes substituem-na com dependency_overrides."""
    return StatsHub(lambda: googol_pb2_grpc.GatewayStub(grpc.insecure_channel(default_address())))

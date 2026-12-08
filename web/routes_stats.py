import asyncio

from fastapi import APIRouter, Depends, Request, WebSocket, WebSocketDisconnect

from web.services.stats_hub import StatsHub, get_hub
from web.templating import render

router = APIRouter()


@router.get("/stats")
def stats_page(request: Request):
    return render(request, "stats.html")


@router.websocket("/ws/stats")
async def stats_websocket(websocket: WebSocket, hub: StatsHub = Depends(get_hub)):
    await websocket.accept()
    await hub.add_client(websocket)              #recebe logo as ultimas estatisticas
    hub.start(asyncio.get_running_loop())        #liga-se a Gateway 
    try:
        while True:
            await websocket.receive_text()      
    except WebSocketDisconnect:
        pass
    finally:
        await hub.remove_client(websocket)

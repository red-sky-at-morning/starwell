import httpx_sse
import httpx
from stamina import retry_context
# import requests
# import asyncio
# import json

from webhooks import members
import response_functions

with open("meta/SHEAF.txt") as file:
        global API_KEY
        API_KEY = file.readline().strip()

# on startup, subscribe to sse events
async def startup(self) -> None:
    
    # remove sky from front if she's not here (we do still have to have Someone there by default, starwell doesn't support having nobody)
    try:
        curr = httpx.get(f"https://many.skiesatmorning.com/v1/fronts/current", headers={
            "Authorization": f"Bearer {API_KEY}"
        }).raise_for_status().json()
    except httpx.HTTPStatusError as e:
        return
    
    state = False
    # get the current members        
    curr_members = curr[0].get("member_ids", [])
    for member in curr_members:
        st_member = sheaf_id_to_member(member)
        if not st_member == members.get_member("sky"):
            continue
        state = True
    if not state:
        self.curr_member = sheaf_id_to_member(curr_members[0])
    
    # establish sse connection with timeouts and retries
    async with httpx.AsyncClient(timeout=httpx.Timeout(60, write=None)) as client:
        # await aiter_retrying(self, client)

# @retry(on=httpx.ReadError)
# async def aiter_retrying(self, client):
        async for attempt in retry_context(on=httpx.HTTPError):
            with attempt:
                async with httpx_sse.aconnect_sse(
                    client, "GET", "https://many.skiesatmorning.com/v1/fronts/stream",
                    headers={ "Authorization": f"Bearer {API_KEY}" }
                ) as event_source:
                    async for event in event_source.aiter_sse():
                        # print(event)
                        if not event.data:
                            # ignore heartbeat events
                            # (they still extend the asyncClient though)
                            continue
                        
                        data = event.json()
                        # data = json.JSONDecoder().decode(event.data)
                        data["event_type"] = event.event
                        # print(data)
                        
                        fronts = []
                        match data.get("event_type"):
                            case "snapshot":
                                fronts = data.get("fronting")
                                print(f"sheaf ids in front: {fronts}")
                            case "front_change":
                                fronts = data.get("after")
                                print(f"sheaf ids in front: {fronts}")

                        custom_status = []
                        for front in data.get("fronts"):
                            if front.get("custom_status", ""):
                                custom_status.append(front.get("custom_status", ""))
                        self.sheaf_status["custom_status"] = ", ".join(custom_status)
                        self.sheaf_status["members"] = []
                        for member in fronts:
                            member = sheaf_id_to_member(member)
                            if member is None:
                                continue
                            self.sheaf_status["members"].append(member)
                        # print("sheaf_status assigned")
                        await response_functions.presence(self, {"type":"presence","default":True},None)

def sheaf_id_to_member(id) -> dict | None:
    member = httpx.get(f"https://many.skiesatmorning.com/v1/members/{id}", headers={
        "Authorization": f"Bearer {API_KEY}"
    })
    # assert isinstance(member, requests.Response)
    if (member.is_error):
        return None
    member = member.json().get("pluralkit_id", None)
    if member is not None:
        member = members.get_member(member)
        return member
    return None
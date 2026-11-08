import json
import random
import discord
import re
import datetime
import dateparser

with open("webhooks/meta/members.json", "r") as file:
    members:dict = json.load(file)

with open("meta/params.json", "r") as params:
    params_json = json.load(params)
    self_id = params_json.get("id")

async def get_or_make_webhook(channel:discord.TextChannel) -> discord.Webhook:
    if not type(channel) is discord.TextChannel:
        match type(channel):
            case discord.Thread:
                channel = channel.parent
            case _:
                raise TypeError("get_or_make_webhook(channel): channel was not isntanceOf textChannel or textChannel-like")
    hooks = await channel.webhooks()
    hooks = list([item for item in hooks if item.user.id == self_id])
    if hooks:
        return hooks[0]
    hook = await channel.create_webhook(name="STARWELL member webhook",reason="initial creation. if there are more than one of these, something is wrong.")
    return hook

def handle(command:list[str], curr:dict, default:dict, ap:bool, message:discord.Message) -> list[dict]:
    # member (list <all|tags|none>)(show <all|tags|none>)(id|none)
    
    # show front if just the command is sent
    if len(command) <= 2:
        return member_info(get_front(curr, default, ap), message.guild)
    
    match command[1].lower():
        case "list":
            if len(command) <= 3:
                return list_all(message.guild)
            if command[2] == "all":
                return list_all(message.guild)
            else:
                return list_by_tag(command[2].lower(), message.guild)
        case "show":
            if len(command) <= 3:
                return member_info(get_front(curr, default, ap), message.guild)
            if command[2] == "all":
                return show_all(message.guild)
            else:
                if command[2].lower() in members.keys():
                    return member_info(command[2].lower(), message.guild)
                else:
                    return show_by_tag(message.guild, command[2].lower())
        case _:
            return member_info(command[1].lower(), message.guild)

# helpers

def filter_members(func) -> dict:
    out = {}
    for key, member in members["members"].items():
        if func(key, member):
            out[key] = member
    return out

def check_birthday_id(id) -> bool:
    member = get_member(id)
    return check_birthday(member)

def check_birthday(member) -> bool:
    if member.get("birthday", None) is None:
        return False
    date = dateparser.parse(member.get("birthday")).date()
    today = datetime.datetime.today().date()
    if (date == today):
        return True

def get_nickname_by_id(id:str, server:discord.Guild):
    member = members["members"].get(id)
    return get_nickname(member, server)

def get_nickname(member:dict, server:discord.Guild):
    if "copy-nick" in member.get("tags-util", []):
        # print(server)
        id = members["meta"].get("user_id", -1)
        user = server.get_member(id)
        # print(server.members)
        return user.nick if user.nick is not None else user.global_name
    
    return member.get("nick", {}).get(server.id.__str__(), member.get("username"))

def get_server_tag(server:discord.Guild | int):
    tags = members["meta"].get("server_tags", {})
    if type(server) is discord.Guild:
        return tags.get(server.id.__str__(), members["meta"].get("default_tag"))
    if type(server) is int:
        return tags.get(server.__str__(), members["meta"].get("default_tag"))

# (name, username (uname), username-if-nick, username-nickname, pronouns, emoji)
def replace_tag_placeholders(server, tag:str, member:dict|str):
    if type(member) is str:
        member = get_member(member)
    placeholders = re.finditer(r"(%\S*[\.:])?([\$!]\S*(?::(.{2})|\b))", tag)
    for placeholder in placeholders:
        tag = replace_placeholder(server, tag, placeholder, member)
    print(tag)
    return tag

# "$pronouns:[]"
# replace the above with [pronouns] if present, else replace with nothing
# "$pronouns"
# replace the above with pronouns if present, else replace with nothing
# %nick.$pronouns
# replace the above with pronouns if nick is not present, otherwise do nothing
# %nick:$pronouns

# each match object
# group 1: quantifier
# group 2: replacer
# group 3: braces
def replace_placeholder(server, tag:str, placeholder:re.Match, member:dict) -> str:
    # print(placeholder.groups())
    text = placeholder.group(0)
    pred = placeholder.group(1)
    repl = placeholder.group(2)
    brace = placeholder.group(3)
    
    if repl[0] not in ("$", "!"):
        return tag
    mode = repl[0]
    repl = repl[1:]
    if brace is None:
        brace = ""
    else:
        repl = repl.removesuffix(f":{brace}")
    if len(brace) not in (0, 2):
        return tag
    
    repl_val = ""
    if mode == "!":
        repl_val = repl
    if mode == "$":
        repl_val = member.get(repl, "")
        if repl == "name":
            repl_val = member.get("names", [])[member.get(repl)]
        if (repl == "nickname") or (repl == "nick"):
            repl_val = get_nickname(member, server)
        if (repl == "birthday"):
            if check_birthday(member):
                repl_val = "🎉"
            else:
                repl_val = ""
    
    if pred is not None:
        if pred[0] != "%":
            return tag
        pred = pred.removeprefix("%")
        # this variable is backwards
        invert = pred[-1] != "."
        pred = pred.removesuffix(".")
        pred = pred.removesuffix(":")
        
        pred_val = member.get(pred, "")
        if pred == "name":
            pred_val = member.get("names", [])[member.get(pred)]
        if (pred == "nickname") or (pred == "nick"):
            username = member.get("username")
            pred_val = get_nickname(member, server) != username
        if (pred == "birhday"):
            pred_val = check_birthday(member)
        
        if bool(pred_val) != invert:
            repl_val = ""
    
    if not repl_val:
        return tag.replace(text, "")
    else:
        if brace:
            return tag.replace(text, f"{brace[0]}{repl_val}{brace[1]}")
        return tag.replace(text, repl_val)

def set_server_tag(server:discord.Guild | int, tag:str|None):
    tags = members["meta"]["server_tags"]
    
    if type(server) is discord.Guild:
        id = server.id.__str__()
    if type(server) is int:
        id = server.__str__()
    
    if not tag:
        if tags.get(id, None):
            del tags[id]
    else:
        tags[id] = tag
    
    with open("webhooks/meta/members.json", "w") as file:
        json.dump(members, file)

def get_member(id:str) -> dict | None:
    return members["members"].get(id, None)

def get_member_by_username(username:str) -> str:
    for key, val in members["members"].items():
        if val.get("username", "") == username:
            return key

def get_front(curr:dict, default:dict, ap:bool) -> str:
    if ap:
        return get_member_by_username(curr.get("username"))
    else:
        return get_member_by_username(default.get("username"))

def get_all_replacements() -> dict:
    out = {name:item.get("replacement", None) for name, item in members["members"].items()}
    out["blur"] = members["meta"].get("blur_repl")
    return out



def list_all(server:discord.Guild) -> list[dict]:
    member_list = []
    for key, member in sorted(filter_members(lambda x, y: not "no-list" in y.get("tags-util", [])).items()):
        username = f"@{member.get("username")}"
        nick = get_nickname_by_id(key, server)
        if nick is not None:
            username = f"@{nick}"
        member_list.append(f"`{key}`: {member.get("names", "")[member.get("name")]} ({member.get("pronouns", "none set")}) {username} {f'\n- *{member.get("desc-short", "")}*' if member.get("desc-short", None) is not None else ""}")

    hidden_members = filter_members(lambda x, y: ("no-list" in y.get("tags-util", [])))

    count = f"{str(len(member_list))}"
    if len(hidden_members):
        count += f" (+{str(len(hidden_members))} hidden for {str(len(hidden_members) + len(member_list))} total)"
    desc = members["meta"].get("desc").replace("$count", count)
    tag = get_server_tag(server)
    tag = re.sub(r"\$(\S*)(?::(.)(.)|\b)", r"\2\1\3", tag)
    if not tag:
        tag = "None set"
    desc = desc.replace("$tag", tag)
    
    colors = list(member.get("color", "#5b6078") for member in filter_members(lambda x, y: not "no-list" in y.get("tags-util", [])).values())
    color = random.randint(0, len(colors)-1)
    embed = discord.Embed(color=discord.Color.from_str(colors[color]), title=f"The Daybreak System",description=desc)
    
    member_list = "\n".join(member_list)
    embed.add_field(name="Members", value=member_list)
    
    embed.set_footer(text="To see more information about a member, use &member <id>. \nIds are listed before information about a member.")

    return [{"type":"message","message":"","embed":[embed],"except":True}]

def list_by_tag(tag:str, server:discord.Guild):
    member_list = []
    for key, member in sorted(filter_members(lambda x, y: (not "no-list" in y.get("tags-util", [])) and (tag in y.get("tags-util", []) + y.get("tags-desc", []))).items()):
        username = f"@{member.get("username")}"
        nick = get_nickname_by_id(key, server)
        if nick is not None:
            username = f"@{nick}"
        member_list.append(f"`{key}`: {member.get("names", "")[member.get("name")]} ({member.get("pronouns", "none set")}) {username} {f'\n- *{member.get("desc-short", "")}*' if member.get("desc-short", None) is not None else ""}")

    hidden_members = filter_members(lambda x, y: ("no-list" in y.get("tags-util", [])) and (tag in y.get("tags-util", []) + y.get("tags-desc", [])))

    count = f"{str(len(member_list))}"
    if len(hidden_members):
        count += f" (+{str(len(hidden_members))} hidden for {str(len(hidden_members) + len(member_list))} total)"
    desc = members["meta"].get("desc-long").replace("$count", count)
    server_tag = get_server_tag(server)
    server_tag = re.sub(r"\$(\S*)(?::(.)(.)|\b)", r"\2\1\3", server_tag)
    if not server_tag:
        server_tag = "None set"
    desc = desc.replace("$tag", server_tag)
    
    colors = list(member.get("color", "#5b6078") for member in filter_members(lambda x, y: (not "no-list" in y.get("tags-util", [])) and (tag in y.get("tags-util", []) + y.get("tags-desc", []))).values())
    color = random.randint(0, len(colors)-1)
    if len(colors) == 0:
        colors = ["#cb2956"]
        color = 0
    embed = discord.Embed(color=discord.Color.from_str(colors[color]), title=f"Members with tag `{tag}`",description=desc)

    member_list = "\n".join(member_list)
    if member_list != '':
        embed.add_field(name="Members", value=member_list)
    else:
        embed.add_field(name="Members", value=f"No members with tag `{tag}`. Sorry!")

    embed.set_footer(text="To see more information about a member, use &member <id>")

    return [{"type":"message","message":"","embed":[embed],"except":True}]

# funcs for showing

def show_all(server:discord.Guild) -> list[dict]:
    response = []
    for key in sorted(filter_members(lambda x, y: not "no-list" in y.get("tags-util", [])).keys()):
        response += member_info(key, server)
    return response

def show_by_tag(server:discord.Guild, tag:str) -> list[dict]:
    response = []
    for key in sorted(filter_members(lambda x, y: (not "no-list" in y.get("tags-util", [])) and (tag in y.get("tags-desc", []))).keys()):
        response += member_info(key, server)
    return response

def member_info(id:str, server:discord.Guild) -> list[dict]:
    member = members["members"].get(id, None)
    if not member:
        return[{"type":"message","message":"That member does not exist (yet?)! Sorry!", "except": True}]

    names_l = member.get("names").copy()
    del names_l[member.get("name", 0)]
    embed_desc = f"{member.get("names")[member.get("name", 0)]}{f' ({member.get("pronouns")})' if member.get("pronouns") else ""}"
    member_desc = member.get("desc-short", None)
    if member_desc is not None:
        embed_desc += f"\n *{member_desc}*"
    embed_desc += f"\n\n{member.get("desc-long", "")}"
    
    embed_title = f"@{member.get("username")}"
    nick = get_nickname_by_id(id, server)
    if nick is not None and nick != member.get("username"):
        embed_title = f"{nick} ({embed_title})"

    embed = discord.Embed(color=discord.Color.from_str(member.get("color", "#5b6078")),title=f"{embed_title}",description=embed_desc)
    embed.set_thumbnail(url=member.get("avatar", None))

    if member.get("banner", None) is not None:
        embed.set_image(url=member.get("banner"))
        # embed.add_field(value=)

    if names_l:
        embed.add_field(name="Aka", value=", ".join(names_l), inline=False)
    if member.get("presence"):
        presence = member.get("presence")
        if member.get("emoji", None) is not None: presence = f"{member.get("emoji")} | {presence}"
        embed.add_field(name="Status", value=presence, inline=False)
    if member.get("replacement"):
        embed.add_field(name="Text", value=member.get("replacement"), inline=False)
    
    if member.get("birthday"):
        # print(member.get("birthday"))
        date = dateparser.parse(member.get("birthday"))
        is_birthday = check_birthday(member)
        # print(datetime.datetime.strptime(member.get("birthday"), "%F"))
        embed.add_field(name="Birthday", value=f"{date.strftime("%b %d")}{" 🎉" if is_birthday else ""}")
        
    desc = ""
    if member.get("tags-util"):
        desc += f"Util: {str(member.get("tags-util")).strip("[]").replace("'", "")}"
    
    if member.get("tags-desc"):
        if (member.get("tags-util")):
            desc += " | "
        desc += f"Desc: {str(member.get("tags-desc")).strip("[]").replace("'", "")}"

    if desc:
        embed.set_footer(text=desc)

    return [{"type":"message","message":"","embed":[embed], "except":True}]

# usermods

def handle_usermod(id:str, args:list[str], type:str, server:int):
    if type not in ("add", "edit"):
        return [{"type":"message", "message":"Sorry, I don't know how to perform that action!","except":True}]
    match type:
        case "add":
            if add_member(id):
                out = [{"type":"message","message":f"Added a new member with id {id}","except":True}]
                return out
            return [{"type":"message", "message":"Sorry, I don't know how to add that user!","except":True}]
        case "edit":
            match edit_member(id, args[0], args[1], server=server):
                case "invalid key":
                    out = [{"type":"message","message":f"That is not a field that you can edit!", "except":True}]
                case "invalid id":
                    out = [{"type":"message","message":f"That member does not exist!", "except":True}]
                case "presence changed":
                    out = [{"type":"message","message":f"Edited member {id}'s {args[0]}: {args[1]}", "except":True},{"type":"presence","default":True}]
                case _:
                    out = [{"type":"message","message":f"Edited member {id}'s {args[0]}: {args[1]}", "except":True}]
            return out

def add_member(id:str) -> bool:
    id = id[:6]
    members["members"][id] = {"name":0, "names":[id.capitalize()], "username":id}
    with open("webhooks/meta/members.json", "w") as file:
        json.dump(members, file)
    return True

valid_keys:tuple = ("name", "names", "username", "pronouns", "avatar", "color", "desc-short", "desc-long", "replacement", "tags", "presence", "status", "emoji", "nick", "id", "banner", "birthday")
def edit_member(id:str, key:str, val:any, **kwargs) -> str:
    if key not in valid_keys:
        return "invalid key"
    if id not in members["members"].keys():
        return "invalid id"
    out = 1
    match key:
        case "name":
            if val in members["members"][id]["names"]:
                members["members"][id][key] = members["members"][id]["names"].index(val)
            else:
                members["members"][id]["names"].append(val)
                members["members"][id][key] = members["members"][id]["names"].index(val)
        case "tags":
            tagtype = "tags-desc"
            if val in members["meta"].get("tags-util"):
                tagtype = "tags-util"
            tags = members["members"][id].get(tagtype, [])
            if val in tags:
                tags.remove(val)
            else:
                tags.append(val)
            members["members"][id][tagtype] = tags
        case "names":
            tags = members["members"][id].get(key, [])
            if val in tags:
                name = tags[members["members"][id]["name"]]
                tags.remove(val)
                members["members"][id]["name"] = tags.index(name)
            else:
                tags.append(val)
            members["members"][id][key] = tags
        case "presence" | "status":
            members["members"][id]["presence"] = val
            out = "presence changed"
        case "nick" | "nickname":
            server_id = kwargs.get("server")
            if server_id is None:
                return 0
            if members["members"].get(id).get("nick", None) is None:
                members["members"][id]["nick"] = {}
            if not val:
                if members["members"][id]["nick"][server_id.__str__()]:
                    del members["members"][id]["nick"][server_id.__str__()]
                else:
                    return 0
            else:
                members["members"][id]["nick"][server_id.__str__()] = val
        case "birthday":
            date = dateparser.parse(val)
            if date is None:
                return 0
            print(date.strftime("%F"))
            members["members"][id][key] = date.strftime("%F")
        case "id":
            member_data = members["members"][id]
            del members["members"][id]
            members["members"][val] = member_data
        case _:
            members["members"][id][key] = val
    with open("webhooks/meta/members.json", "w") as file:
        json.dump(members, file)
    return out
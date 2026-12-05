from user_agents import parse

BASE62_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
BASE = len(BASE62_ALPHABET)

def encode_base62(num: int) -> str:
    if num == 0:
        return BASE62_ALPHABET[0]
    chars = []
    while num > 0:
        num, rem = divmod(num, BASE)
        chars.append(BASE62_ALPHABET[rem])
    return "".join(reversed(chars))

def parse_device_type(user_agent_str: str | None) -> str:
    if not user_agent_str:
        return "Unknown"
    ua = parse(user_agent_str)
    if ua.is_bot:
        return "Bot"
    if ua.is_mobile:
        return "Mobile"
    if ua.is_tablet:
        return "Tablet"
    if ua.is_pc:
        return "Desktop"
    return "Other"
from flask import Flask, request, jsonify
import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
import time
import json
import base64
import sys
import binascii
from datetime import datetime
from urllib.parse import urlparse, parse_qs
import urllib3

# --- Game Version Config & Protobuf Imports ---
import game_version
import my_pb2
import output_pb2

# SSL Warnings বন্ধ করা
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = Flask(__name__)

# JSON এর সিরিয়াল যেন এলোমেলো না হয়
app.config['JSON_SORT_KEYS'] = False
if hasattr(app, 'json'):
    app.json.sort_keys = False

# ==========================================
# CONSTANTS & CONFIG
# ==========================================
AES_KEY = bytes([89, 103, 38, 116, 99, 37, 68, 69, 117, 104, 54, 37, 90, 99, 94, 56])
AES_IV = bytes([54, 111, 121, 90, 68, 114, 50, 50, 69, 51, 121, 99, 104, 106, 77, 37])

from google.protobuf import message_factory
from google.protobuf import descriptor_pool

pool = descriptor_pool.Default()
pool.AddSerializedFile(b'\n\ndata.proto"7\n\x12InnerNestedMessage\x12\x0f\n\x07\x66ield_6\x18\x06 \x01(\x03\x12\x10\n\x08\x66ield_14\x18\x0e \x01(\x03"\x87\x01\n\nNestedItem\x12\x0f\n\x07\x66ield_1\x18\x01 \x01(\x05\x12\x0f\n\x07\x66ield_2\x18\x02 \x01(\x05\x12\x0f\n\x07\x66ield_3\x18\x03 \x01(\x05\x12\x0f\n\x07\x66ield_4\x18\x04 \x01(\x05\x12\x0f\n\x07\x66ield_5\x18\x05 \x01(\x05\x12$\n\x07\x66ield_6\x18\x06 \x01(\x0b\x32\x13.InnerNestedMessage"@\n\x0fNestedContainer\x12\x0f\n\x07\x66ield_1\x18\x01 \x01(\x05\x12\x1c\n\x07\x66ield_2\x18\x02 \x03(\x0b\x32\x0b.NestedItem"A\n\x0bMainMessage\x12\x0f\n\x07\x66ield_1\x18\x01 \x01(\x05\x12!\n\x07\x66ield_2\x18\x02 \x03(\x0b\x32\x10.NestedContainerb\x06proto3')

MainMessage = message_factory.GetMessageClass(pool.FindMessageTypeByName('MainMessage'))
InnerNestedMessage = message_factory.GetMessageClass(pool.FindMessageTypeByName('InnerNestedMessage'))

# ==========================================
# ROOT ENDPOINT (API GUIDELINE)
# ==========================================
@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "Developer": "Riduanul Islam",
        "TelegramBot": "https://t.me/RiduanFFBot",
        "TelegramChannel": "https://t.me/RiduanOfficialBD",
        "Project": "Free Fire Profile API",
        "Message": "Welcome to Free Fire Profile Multi-Auth API",
        "API_Usage_Guide": {
            "API_Format": {
                "Token": "/add-profile?token=[JWT_Token]&itemid=[Item_IDs]",
                "EAT_Token": "/add-profile?eat_token=[EAT_Token]&itemid=[Item_IDs]",
                "Access_Token": "/add-profile?access_token=[Access_Token]&itemid=[Item_IDs]",
                "UID_Password": "/add-profile?uid=[UID]&password=[Password]&itemid=[Item_IDs]"
            },
            "Examples": {
                "Single_Item": "/add-profile?token=eyJhbG...&itemid=205000000",
                "Multiple_Items": "/add-profile?token=eyJhbG...&itemid=205000000/205000001/205000002"
            }
        }
    })

# ==========================================
# GARENA AUTHENTICATION LOGIC
# ==========================================
def encrypt_message(plaintext, key_bytes, iv_bytes):
    cipher = AES.new(key_bytes, AES.MODE_CBC, iv_bytes)
    padded_message = pad(plaintext, AES.block_size)
    return cipher.encrypt(padded_message)

def get_oauth_token(uid, password):
    oauth_url = "https://100067.connect.garena.com/oauth/guest/token/grant"
    payload = {
        'uid': uid,
        'password': password,
        'response_type': "token",
        'client_type': "2",
        'client_secret': "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3",
        'client_id': "100067"
    }
    headers = {
        'User-Agent': f"GarenaMSDK/{game_version.MSDK_VERSION}({game_version.USER_AGENT_MODEL} ;{game_version.ANDROID_OS_VERSION};pt;BR;)",
        'Connection': "Keep-Alive",
        'Accept-Encoding': "gzip"
    }
    try:
        oauth_response = requests.post(oauth_url, data=payload, headers=headers, timeout=10)
        if oauth_response.status_code == 200:
            oauth_data = oauth_response.json()
            if 'access_token' in oauth_data and 'open_id' in oauth_data:
                return oauth_data, None
    except Exception as e:
        return None, f"OAuth request error: {str(e)}"
    return None, "OAuth failed. Check UID and Password."

def major_login(access_token, open_id, key_bytes, iv_bytes, platform_type=4):
    try:
        game_data = my_pb2.GameData()
        game_data.timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        game_data.game_name = "free fire"
        game_data.game_version = int(game_version.CLIENT_VERSION_CODE) if game_version.CLIENT_VERSION_CODE.isdigit() else 1
        game_data.version_code = game_version.CLIENT_VERSION
        game_data.os_info = f"{game_version.ANDROID_OS_VERSION} / API-29 (PI/rel.cjw.20220518.114133)"
        
        game_data.device_type = "Handheld"
        game_data.network_provider = "Verizon Wireless"
        game_data.connection_type = "WIFI"
        game_data.screen_width = 1280
        game_data.screen_height = 960
        game_data.dpi = "240"
        game_data.cpu_info = "ARMv7 VFPv3 NEON VMH | 2400 | 4"
        game_data.total_ram = 5951
        game_data.gpu_name = "Adreno (TM) 640"
        game_data.gpu_version = "OpenGL ES 3.0"
        game_data.user_id = "Google|74b585a9-0268-4ad3-8f36-ef41d2e53610"
        game_data.ip_address = "172.190.111.97"
        game_data.language = "en"
        game_data.open_id = open_id
        game_data.access_token = access_token
        game_data.platform_type = platform_type
        game_data.field_99 = str(platform_type)
        game_data.field_100 = str(platform_type)

        serialized_data = game_data.SerializeToString()
        encrypted_data = encrypt_message(serialized_data, key_bytes, iv_bytes)
        hex_encrypted_data = binascii.hexlify(encrypted_data).decode('utf-8')

        url = "https://loginbp.ggpolarbear.com/MajorLogin"
        headers = {
            "User-Agent": f"Dalvik/2.1.0 (Linux; U; {game_version.ANDROID_OS_VERSION}; {game_version.USER_AGENT_MODEL} Build/PI)",
            "Connection": "Keep-Alive",
            "Accept-Encoding": "gzip",
            "Content-Type": "application/octet-stream",
            "Expect": "100-continue",
            "X-Unity-Version": game_version.UNITY_VERSION,
            "X-GA": "v1 1",
            "ReleaseVersion": game_version.RELEASE_VERSION
        }
        edata = bytes.fromhex(hex_encrypted_data)

        response = requests.post(url, data=edata, headers=headers, timeout=10, verify=False)

        if response.status_code == 200:
            data_dict = {}
            try:
                example_msg = output_pb2.Garena_420()
                example_msg.ParseFromString(response.content)
                data_dict = {field.name: getattr(example_msg, field.name)
                             for field in example_msg.DESCRIPTOR.fields
                             if field.name not in ["binary", "binary_data", "Garena420"]}
            except Exception:
                try:
                    data_dict = response.json()
                except Exception:
                    pass

            if data_dict and "token" in data_dict:
                return {"token": data_dict["token"]}, None
        return None, "MajorLogin failed in Garena servers"
    except Exception as e:
        return None, f"MajorLogin error: {str(e)}"

def get_access_token_from_eat(eat_token):
    try:
        url = f"https://api-otrss.garena.com/support/callback/?access_token={eat_token}"
        response = requests.get(url, allow_redirects=True, timeout=30, verify=False)
        
        if 'help.garena.com' in response.url:
            parsed = urlparse(response.url)
            params = parse_qs(parsed.query)
            
            if 'access_token' in params:
                access_token = params['access_token'][0]
                inspect_url = f"https://100067.connect.garena.com/oauth/token/inspect?token={access_token}"
                inspect_response = requests.get(inspect_url, timeout=15, verify=False)
                
                if inspect_response.status_code == 200:
                    token_data = inspect_response.json()
                    if 'open_id' in token_data and 'platform' in token_data:
                        return {
                            'success': True,
                            'access_token': access_token,
                            'open_id': token_data['open_id'],
                            'platform_type': token_data.get('platform', 4)
                        }
        return {'success': False, 'error': 'Invalid EAT token provided'}
    except Exception as e:
        return {'success': False, 'error': f'EAT conversion error: {str(e)}'}

def get_jwt_from_access_token(access_token):
    try:
        inspect_url = f"https://100067.connect.garena.com/oauth/token/inspect?token={access_token}"
        inspect_response = requests.get(inspect_url, timeout=15, verify=False)
        
        if inspect_response.status_code == 200:
            token_data = inspect_response.json()
            if 'open_id' in token_data:
                platform_type = token_data.get('platform', 4)
                open_id = token_data['open_id']
                
                key_bytes = AES_KEY[:16]
                iv_bytes = AES_IV[:16]
                login_result, error = major_login(access_token, open_id, key_bytes, iv_bytes, platform_type)
                if login_result:
                    return {
                        'success': True,
                        'jwt_token': login_result['token']
                    }
        return {'success': False, 'error': 'Invalid Access Token provided'}
    except Exception as e:
        return {'success': False, 'error': f'Access Token conversion error: {str(e)}'}

def generate_jwt_from_credentials(uid, password):
    oauth_data, error = get_oauth_token(uid, password)
    if error:
        return None, error
    access_token = oauth_data['access_token']
    open_id = oauth_data['open_id']
    key_bytes = AES_KEY[:16]
    iv_bytes = AES_IV[:16]
    login_result, error = major_login(access_token, open_id, key_bytes, iv_bytes, 4)
    if error:
        return None, error
    return login_result['token'], None

def extract_jwt_from_request(params):
    token = params.get('token')
    eat_token = params.get('eat_token')
    access_token = params.get('access_token')
    uid = params.get('uid')
    password = params.get('password')
    
    if token: return token, "JWT Token", None
    if eat_token:
        eat_result = get_access_token_from_eat(eat_token)
        if eat_result.get('success'):
            res, err = major_login(eat_result['access_token'], eat_result['open_id'], AES_KEY[:16], AES_IV[:16], eat_result.get('platform_type', 4))
            if res: return res['token'], "EAT Token", None
            return None, "EAT Token", err
        return None, "EAT Token", eat_result.get('error')
    if access_token:
        access_result = get_jwt_from_access_token(access_token)
        if access_result.get('success'): return access_result['jwt_token'], "Access Token", None
        return None, "Access Token", access_result.get('error')
    if uid and password:
        jwt_token, err = generate_jwt_from_credentials(uid, password)
        if jwt_token: return jwt_token, "UID & Password", None
        return None, "UID & Password", err
            
    return None, "Unknown", "Missing authentication! Provide token, eat_token, access_token OR uid & password"

# ==========================================
# PROFILE ADD HELPERS
# ==========================================
def decode_jwt_noverify(token: str):
    try:
        parts = token.split(".")
        if len(parts) < 2: return None
        payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64).decode())
        return payload
    except Exception:
        return None

def get_server_url(lock_region: str):
    region = lock_region.upper()
    region_map = {
        "IND": "https://client.ind.freefiremobile.com/SetPlayerGalleryShowInfo",
        "BR": "https://client.us.freefiremobile.com/SetPlayerGalleryShowInfo", 
        "US": "https://client.us.freefiremobile.com/SetPlayerGalleryShowInfo",
        "SAC": "https://client.us.freefiremobile.com/SetPlayerGalleryShowInfo",
        "NA": "https://client.us.freefiremobile.com/SetPlayerGalleryShowInfo",
        "BD": "https://clientbp.ggwhitehawk.com/SetPlayerGalleryShowInfo", 
        "EU": "https://clientbp.ggblueshark.com/SetPlayerGalleryShowInfo",
        "ME": "https://clientbp.ggblueshark.com/SetPlayerGalleryShowInfo",
        "ID": "https://clientbp.ggblueshark.com/SetPlayerGalleryShowInfo",
        "TH": "https://clientbp.ggblueshark.com/SetPlayerGalleryShowInfo",
        "VN": "https://clientbp.ggblueshark.com/SetPlayerGalleryShowInfo",
        "SG": "https://clientbp.ggblueshark.com/SetPlayerGalleryShowInfo",
        "PK": "https://clientbp.ggblueshark.com/SetPlayerGalleryShowInfo",
        "MY": "https://clientbp.ggblueshark.com/SetPlayerGalleryShowInfo",
        "PH": "https://clientbp.ggblueshark.com/SetPlayerGalleryShowInfo",
        "RU": "https://clientbp.ggblueshark.com/SetPlayerGalleryShowInfo",
        "AFR": "https://clientbp.ggblueshark.com/SetPlayerGalleryShowInfo"
    }
    return region_map.get(region, "https://clientbp.ggblueshark.com/SetPlayerGalleryShowInfo")

def send_items_to_garena(item_list, jwt_token, url):
    data = MainMessage()
    data.field_1 = 1
    
    container1 = data.field_2.add()
    container1.field_1 = 1
    
    items_config = [
        {"field_1": 2, "field_4": 1},
        {"field_1": 2, "field_4": 1, "field_5": 4},
        {"field_1": 2, "field_4": 1, "field_5": 2},
        {"field_1": 13, "field_3": 1},
        {"field_1": 13, "field_3": 1, "field_4": 2},
        {"field_1": 13, "field_3": 1, "field_5": 2},
        {"field_1": 13, "field_3": 1, "field_5": 4},
        {"field_1": 13, "field_3": 1, "field_4": 2, "field_5": 2},
        {"field_1": 13, "field_3": 1, "field_4": 2, "field_5": 4},
        {"field_1": 13, "field_3": 1, "field_4": 4},
        {"field_1": 13, "field_3": 1, "field_4": 4, "field_5": 2},
        {"field_1": 13, "field_3": 1, "field_4": 4, "field_5": 4},
        {"field_1": 13, "field_3": 1, "field_4": 6},
        {"field_1": 13, "field_3": 1, "field_4": 6, "field_5": 2},
        {"field_1": 13, "field_3": 1, "field_4": 6, "field_5": 4}
    ]
    
    for i, item_id in enumerate(item_list):
        if i >= len(items_config): break
        item_data = items_config[i]
        item = container1.field_2.add()
        item.field_1 = item_data.get("field_1", 0)
        if "field_3" in item_data: item.field_3 = item_data["field_3"]
        if "field_4" in item_data: item.field_4 = item_data["field_4"]
        if "field_5" in item_data: item.field_5 = item_data["field_5"]
        inner = InnerNestedMessage()
        inner.field_6 = int(item_id)
        item.field_6.CopyFrom(inner)

    container2 = data.field_2.add()
    container2.field_1 = 9
    item7 = container2.field_2.add()
    item7.field_4 = 3
    inner7 = InnerNestedMessage()
    inner7.field_14 = 3048205855
    item7.field_6.CopyFrom(inner7)
    
    item8 = container2.field_2.add()
    item8.field_4 = 3
    item8.field_5 = 3
    inner8 = InnerNestedMessage()
    inner8.field_14 = 3048205855
    item8.field_6.CopyFrom(inner8)

    data_bytes = data.SerializeToString()
    padded_data = pad(data_bytes, AES.block_size)
    cipher = AES.new(AES_KEY, AES.MODE_CBC, AES_IV)
    encrypted_data = cipher.encrypt(padded_data)

    headers = {
        "Authorization": f"Bearer {jwt_token}",
        "X-Unity-Version": game_version.UNITY_VERSION,
        "X-GA": "v1 1",
        "ReleaseVersion": game_version.RELEASE_VERSION,
        "Content-Type": "application/octet-stream",
        "User-Agent": f"Dalvik/2.1.0 (Linux; U; {game_version.ANDROID_OS_VERSION}; {game_version.USER_AGENT_MODEL} Build/RP1A.200720.012)",
        "Accept-Encoding": "gzip"
    }

    try:
        response = requests.post(url, headers=headers, data=encrypted_data, timeout=10, verify=False)
        return response.status_code
    except Exception as e:
        return 500

def generate_base_response(status, message):
    return {
        "Developer": "Riduanul Islam",
        "TelegramBot": "https://t.me/RiduanFFBot",
        "TelegramChannel": "https://t.me/RiduanOfficialBD",
        "message": message,
        "status": status
    }

# ==========================================
# API ENDPOINTS
# ==========================================
@app.route('/add-profile', methods=['GET', 'POST'])
def add_profile():
    itemid_str = request.values.get('itemid')
    if not itemid_str:
        return jsonify(generate_base_response(False, "Missing itemid parameter")), 400

    raw_item_ids = itemid_str.split('/')[:15]
    valid_format_items = []
    text_error_items = []
    
    for i_id in raw_item_ids:
        clean_id = i_id.strip()
        if not clean_id: continue
        try:
            valid_format_items.append(int(clean_id))
        except ValueError:
            text_error_items.append(clean_id)

    jwt_token, auth_method, error = extract_jwt_from_request(request.values)
    if error or not jwt_token:
        return jsonify(generate_base_response(False, error)), 400

    payload = decode_jwt_noverify(jwt_token)
    if not payload:
        return jsonify(generate_base_response(False, f"Could not decode token obtained via {auth_method}")), 400

    lock_region = payload.get("lock_region", "IND").upper()
    url = get_server_url(lock_region)

    initial_status = send_items_to_garena(valid_format_items, jwt_token, url)
    
    final_success_items = []
    server_rejected_items = list(text_error_items)

    if initial_status == 200:
        final_success_items = valid_format_items
    else:
        for item in valid_format_items:
            check_status = send_items_to_garena([item], jwt_token, url)
            if check_status == 200:
                final_success_items.append(item)
            else:
                server_rejected_items.append(str(item))
                
        if final_success_items:
            send_items_to_garena(final_success_items, jwt_token, url)

    current_time = int(time.time())
    
    # সবগুলো আইটেম ভুল হলে:
    if not final_success_items:
        resp = generate_base_response(False, "Failed to add items. All provided items are invalid or unowned.")
        resp["failed_items"] = server_rejected_items
        resp["auth_method_used"] = auth_method
        resp["lock_region"] = lock_region
        resp["response_code"] = 400
        return jsonify(resp), 400

    # সফল রেসপন্স (আপনার পছন্দমতো অর্ডারে সাজানো):
    out_msg = "Item added to profile successfully"
    if server_rejected_items:
        out_msg = "Items added, but some unowned/invalid items were skipped"
        
    final_resp = generate_base_response(True, out_msg)
    
    # Add-profile অ্যাড করা
    final_resp["Add-profile"] = [{"add_time": current_time, f"item_id{i+1}": vid} for i, vid in enumerate(final_success_items)]
    
    # ঠিক Add-profile এর নিচেই failed_items অ্যাড করা
    if server_rejected_items:
        final_resp["failed_items"] = server_rejected_items
        
    # সবশেষে বাকি ইনফরমেশনগুলো
    final_resp["auth_method_used"] = auth_method
    final_resp["lock_region"] = lock_region
    final_resp["response_code"] = 200
        
    return jsonify(final_resp)

if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
    print(f"[🚀] Starting Multi-Auth Profile Add API on port {port}...")
    app.run(host='0.0.0.0', port=port, debug=False)

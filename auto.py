import requests
import json
import time
from datetime import datetime
from colorama import Fore, Style, init

# Initialize colorama for colored output
init(autoreset=True)

# Configuration Constants
API_URL = "https://api.dawninternet.com"
PING_INTERVAL_MS = 1200000  # 20 minutes
POINTS_PER_PONG = 20
RETRY_COUNT = 5
TIMEOUT_SECONDS = 30
STORAGE_FILE = "extension_data.json"
DATA_FILE = "data.txt"
EXTENSION_ID = "fpdkjdnhkakefebpekbdhillbhonfjjp"

def load_credentials():
    """Load user credentials from data.txt"""
    try:
        with open(DATA_FILE, 'r') as f:
            lines = f.readlines()
            user_id = None
            session_token = None
            
            for line in lines:
                line = line.strip()
                if line.startswith('user_id'):
                    user_id = line.split('=', 1)[1].strip()
                elif line.startswith('session_token'):
                    session_token = line.split('=', 1)[1].strip()
            
            if user_id and session_token:
                print(f"{Fore.GREEN}{Style.BRIGHT}✓ Credentials loaded from {DATA_FILE}{Style.RESET_ALL}")
                return user_id, session_token
            else:
                print(f"{Fore.RED}{Style.BRIGHT}✗ Invalid credentials in {DATA_FILE}{Style.RESET_ALL}")
                return None, None
    except FileNotFoundError:
        print(f"{Fore.RED}{Style.BRIGHT}✗ {DATA_FILE} not found{Style.RESET_ALL}")
        return None, None

def load_data():
    """Loads user and session data from the simulated persistent store."""
    try:
        with open(STORAGE_FILE, 'r') as f:
            data = json.load(f)
            return data
    except (FileNotFoundError, json.JSONDecodeError):
        print(f"{Fore.YELLOW}{Style.BRIGHT}Initializing storage with credentials from {DATA_FILE}{Style.RESET_ALL}")
        user_id, session_token = load_credentials()
        
        if not user_id or not session_token:
            print(f"{Fore.RED}{Style.BRIGHT}✗ Failed to initialize. Check {DATA_FILE}{Style.RESET_ALL}")
            exit(1)
        
        return {
            "user_id": user_id,
            "session_token": session_token,
            "last_ping_time": 0,
            "user_points_data": None
        }

def save_data(data):
    """Saves user and session data to the simulated persistent store."""
    with open(STORAGE_FILE, 'w') as f:
        json.dump(data, f, indent=4)

def clear_user_data():
    """Clears all sensitive user data and resets state."""
    print(f"\n{Fore.RED}{Style.BRIGHT}🚨 401/404 Error detected. Clearing all user data.{Style.RESET_ALL}")
    data = load_data()
    data["user_id"] = "NA"
    data["session_token"] = "NA"
    data["user_points_data"] = None
    data["last_ping_time"] = 0
    save_data(data)

def api_request(url, method="GET", json_data=None):
    """Handles API requests with session token, retries, and error handling."""
    data = load_data()
    session_token = data.get("session_token")
    
    if not session_token or session_token == "NA":
        print(f"{Fore.YELLOW}No session token available. Skipping API call.{Style.RESET_ALL}")
        return None

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {session_token}",
    }
    
    for i in range(1, RETRY_COUNT + 1):
        try:
            response = requests.request(
                method,
                url,
                headers=headers,
                json=json_data,
                timeout=TIMEOUT_SECONDS
            )
            
            if response.status_code in [401, 404]:
                clear_user_data()
                return None
            
            return response

        except requests.exceptions.Timeout:
            print(f"{Fore.YELLOW}Request timeout on attempt {i}. Retrying...{Style.RESET_ALL}")
        except requests.exceptions.RequestException as e:
            print(f"{Fore.YELLOW}Network error on attempt {i}: {e}. Retrying...{Style.RESET_ALL}")
            
        if i < RETRY_COUNT:
            time.sleep(3)
    
    print(f"{Fore.RED}API request failed after all retries.{Style.RESET_ALL}")
    return None

def increment_points(data):
    """Increments local points after a successful 'pong' (if points data exists)."""
    user_points_data = data.get("user_points_data")
    if not user_points_data:
        return data

    new_points = user_points_data.get('points', 0) + POINTS_PER_PONG
    user_points_data['points'] = new_points
    user_points_data['updated_at'] = datetime.now().isoformat()
    data["user_points_data"] = user_points_data
    
    total = new_points + user_points_data.get('referral_points', 0)
    print(f"{Fore.GREEN}{Style.BRIGHT}✓ Points incremented by {POINTS_PER_PONG}. New total: {total}{Style.RESET_ALL}")
    return data

def fetch_points():
    """Fetches the latest points data from the API (called by the 10-min alarm)."""
    data = load_data()
    user_id = data.get("user_id")

    if not user_id or user_id == "NA":
        print(f"{Fore.YELLOW}No user ID available, skipping points fetch.{Style.RESET_ALL}")
        return
    
    url = f"{API_URL}/point?user_id={user_id}"
    response = api_request(url, method="GET")
    
    if response and response.ok:
        try:
            res_data = response.json()
            total_points = res_data.get('points', 0) + res_data.get('referral_points', 0)
            print(f"{Fore.CYAN}{Style.BRIGHT}✓ Points synchronized. Total Points: {total_points}{Style.RESET_ALL}")
            
            data["user_points_data"] = res_data
            save_data(data)
        except json.JSONDecodeError:
            print(f"{Fore.RED}✗ Points fetch failed - Invalid JSON response.{Style.RESET_ALL}")
    else:
        print(f"{Fore.RED}✗ Points fetch failed or authorization error.{Style.RESET_ALL}")

def perform_ping():
    """Performs the recurring 'ping' operation (called by the 20-min alarm logic)."""
    data = load_data()
    user_id = data.get("user_id")
    last_ping_time_ms = data.get("last_ping_time", 0)
    current_time_ms = int(time.time() * 1000)

    time_since_last_ping_ms = current_time_ms - last_ping_time_ms
    
    if time_since_last_ping_ms < PING_INTERVAL_MS - 5000:
        needed_s = (PING_INTERVAL_MS - time_since_last_ping_ms) / 1000
        print(f"{Fore.YELLOW}Skipping ping (need {needed_s:.1f}s until 20m interval){Style.RESET_ALL}")
        return

    if not user_id or user_id == "NA":
        print(f"{Fore.YELLOW}No user ID available, skipping ping.{Style.RESET_ALL}")
        return
        
    payload = {
        "user_id": user_id,
        "extension_id": EXTENSION_ID,
        "timestamp": datetime.now().isoformat()
    }
    
    url = f"{API_URL}/ping?role=extension"
    print(f"{Fore.MAGENTA}{Style.BRIGHT}⚡ Running Ping...{Style.RESET_ALL}")
    response = api_request(url, method="POST", json_data=payload)
    
    if response and response.ok:
        print(f"{Fore.GREEN}{Style.BRIGHT}✓ Ping successful - Pong received{Style.RESET_ALL}")
        
        data["last_ping_time"] = current_time_ms
        data = increment_points(data)
        save_data(data)
    else:
        print(f"{Fore.RED}✗ Ping failed to receive an OK response.{Style.RESET_ALL}")

def simulate_extension_worker():
    """recurring alarms of the browser Service Worker."""
    
    width = 60
    print(f"\n{Fore.CYAN}{Style.BRIGHT}{'='*width}")
    print(f"🚀 Dawn Extension Auto Bot".center(width))
    print(f"{Fore.YELLOW}powered by:- ForestArmy{Fore.CYAN}".center(width + 10))
    print(f"{Fore.GREEN}TG: @forestarmy YT: @forestarmy{Fore.CYAN}".center(width + 10))
    print(f"{'='*width}{Style.RESET_ALL}\n")
    
    LOOP_INTERVAL_S = 1200
    counter = 0

    while True:
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        print(f"\n{Fore.BLUE}{Style.BRIGHT}Cycle {counter + 1} ({timestamp}){Style.RESET_ALL}")
        
        perform_ping()
        
        print(f"\n{Fore.CYAN}Running Points Fetch (10m sync){Style.RESET_ALL}")
        fetch_points() 

        counter += 1
        
        print(f"\n{Fore.WHITE}Worker sleeping for {LOOP_INTERVAL_S} seconds...{Style.RESET_ALL}")
        time.sleep(LOOP_INTERVAL_S)

if __name__ == "__main__":
    try:
        simulate_extension_worker()
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}{Style.BRIGHT}Worker stopped by user.{Style.RESET_ALL}")
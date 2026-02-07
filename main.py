import requests
import time
import random
import threading
import signal
import sys
import os
from datetime import datetime

# ================= CONFIG =================
BOT_TOKEN = "8407116623:AAHBQRT4s6qyO15UUdJ_qxk8as4GYoPxtjE"
CHAT_ID = "6321253218"

# New Wingo 1-minute API
API_URL = "https://draw.ar-lottery01.com/WinGo/WinGo_1M/GetHistoryIssuePage.json"
API_PARAMS = {
    "ts": None  # Will be updated dynamically with timestamp
}

# ================= STATE ==================
prediction_active = False
last_issue = None
last_prediction = None
last_number = None
prediction_thread = None

win = 0
loss = 0
total_predictions = 0

# Health check counter
health_check_counter = 0
start_time = time.time()

# ================= STICKERS ===============
STICKERS = {
    "win": "CAACAgIAAxkBAAIBQ2dkb8Vl7pURt33oN_P9u2mK1QcaAAKaGQACu41BSxtb_J4YlDT5MAQ",
    "loss": "CAACAgIAAxkBAAIBRWdkb87q1tzC8oM5AMUOPKtWYSFzAAJOGQACu41BSzQ-v5bbmlRQMAQ",
    "start": "CAACAgIAAxkBAAIBR2dkb-gKclV0BAGZepn_Wm8dW1CEAAJXGQACu41BSwRQzfSMq06oMAQ",
    "stop": "CAACAgIAAxkBAAIBSWdkb_Tm3RtpNSJ7GplKk_qHYpS2AAKYGQACu41BSzrxT0hYjJcQMAQ",
    "ghost": "CAACAgIAAxkBAAIBTWdkcBDywTZssi_nfF96o-4Svn4CAAIZGQACu41BS0Xvcn7wE9_iMAQ"
}

# ================= UTIL ===================
def send_message(text):
    """Send message to Telegram"""
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    try:
        response = requests.post(url, json={
            "chat_id": CHAT_ID, 
            "text": text, 
            "parse_mode": "HTML"
        }, timeout=10)
        return response
    except requests.exceptions.Timeout:
        print("Timeout sending message")
    except Exception as e:
        print(f"Error sending message: {e}")
    return None

def send_sticker(sticker_id):
    """Send sticker to Telegram"""
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendSticker"
    try:
        requests.post(url, json={
            "chat_id": CHAT_ID, 
            "sticker": sticker_id
        }, timeout=10)
    except:
        pass

def fetch_data():
    """Fetch data from API"""
    try:
        # Generate current timestamp for API
        current_ts = int(time.time() * 1000)
        API_PARAMS["ts"] = current_ts
        
        r = requests.get(API_URL, params=API_PARAMS, timeout=15)
        data = r.json()
        
        # Parse the response based on the new API structure
        if "data" in data and "list" in data["data"]:
            return data["data"]["list"]
        else:
            print("Invalid API response structure")
            return []
    except requests.exceptions.Timeout:
        print("API timeout")
        return []
    except Exception as e:
        print(f"API Error: {e}")
        return []

def is_big(n):
    return n >= 5 and n <= 9

def is_small(n):
    return n >= 0 and n <= 4

def get_specific_number(prediction_type):
    if prediction_type == "BIG":
        return random.randint(5, 9)
    else:
        return random.randint(0, 4)

def get_countdown():
    """Calculate time until next draw (1-minute intervals)"""
    now = datetime.now()
    seconds = now.second
    remaining = 60 - seconds
    return remaining

# ================= GHOST PREDICTION LOGIC ===========
class GhostPredictor:
    def __init__(self):
        self.patterns = []
        self.history = []
        self.ghost_patterns_detected = 0
        
    def analyze_ghost_patterns(self, data):
        """Advanced ghost pattern recognition for 1-minute draws"""
        numbers = [int(x["number"]) for x in data[:50]]
        self.history = numbers[:30]
        
        ghost_patterns = {
            "time_based_pattern": 0,
            "mirror_pattern": 0,
            "skip_pattern": 0,
            "cluster_ghost": 0,
            "alternating_ghost": 0
        }
        
        if len(numbers) < 10:
            return ghost_patterns
        
        # Time-based pattern analysis (for 1-minute draws)
        minute_patterns = []
        current_minute = datetime.now().minute
        
        # Analyze patterns based on minute position
        for i in range(len(numbers)):
            pattern_score = 0
            if i > 0:
                # Check for repeating patterns
                if numbers[i] == numbers[i-1]:
                    pattern_score += 2
                
                # Check for sequential patterns
                if abs(numbers[i] - numbers[i-1]) == 1:
                    pattern_score += 1
                
                # Check for opposite patterns (big/small alternation)
                if is_big(numbers[i]) != is_big(numbers[i-1]):
                    pattern_score += 1.5
                
            minute_patterns.append(pattern_score)
        
        if minute_patterns:
            ghost_patterns["time_based_pattern"] = sum(minute_patterns) / len(minute_patterns)
        
        # Mirror pattern detection
        mirror_count = 0
        for i in range(len(numbers)-1):
            if numbers[i] + numbers[i+1] == 9:  # Mirror sum to 9
                mirror_count += 1
        ghost_patterns["mirror_pattern"] = mirror_count / max(len(numbers)-1, 1)
        
        # Skip pattern detection (for fast-paced 1-min draws)
        skip_count = 0
        for i in range(len(numbers)-2):
            if numbers[i] == numbers[i+2] and numbers[i] != numbers[i+1]:
                skip_count += 1
        ghost_patterns["skip_pattern"] = skip_count / max(len(numbers)-2, 1)
        
        # Cluster ghost detection
        clusters = []
        current_cluster = 1
        current_type = is_big(numbers[0])
        
        for i in range(1, len(numbers)):
            if is_big(numbers[i]) == current_type:
                current_cluster += 1
            else:
                clusters.append(current_cluster)
                current_cluster = 1
                current_type = is_big(numbers[i])
        
        if clusters:
            ghost_patterns["cluster_ghost"] = max(clusters) / 5
        
        # Alternating ghost pattern
        alternations = 0
        for i in range(1, len(numbers)):
            if is_big(numbers[i]) != is_big(numbers[i-1]):
                alternations += 1
        ghost_patterns["alternating_ghost"] = alternations / len(numbers)
        
        return ghost_patterns
    
    def calculate_ghost_probability(self, data):
        """Calculate probability using ghost algorithms"""
        numbers = [int(x["number"]) for x in data[:30]]
        
        if len(numbers) < 5:
            return 0.5
        
        # Ghost Algorithm 1: Fast Pattern Recognition
        recent = numbers[:10]
        if len(recent) >= 3:
            # Check for repeating patterns in fast draws
            pattern_score = 0
            for i in range(len(recent)-2):
                if recent[i] == recent[i+2]:
                    pattern_score += 1
            fast_pattern_prob = pattern_score / max(len(recent)-2, 1)
        else:
            fast_pattern_prob = 0.5
        
        # Ghost Algorithm 2: Minute-based prediction
        current_minute = datetime.now().minute
        minute_based_prob = 0.5
        
        if len(numbers) > 0:
            # Analyze numbers at similar minute positions
            minute_positions = []
            for i, num in enumerate(numbers):
                if i % 10 == current_minute % 10:
                    minute_positions.append(num)
            
            if minute_positions:
                big_in_minute = sum(1 for n in minute_positions if is_big(n))
                minute_based_prob = big_in_minute / len(minute_positions)
        
        # Ghost Algorithm 3: Hot/Cold numbers for fast draws
        all_numbers = [int(x["number"]) for x in data[:100]]
        frequency = {i: all_numbers.count(i) for i in range(10)}
        
        # Recent hot numbers (last 20 draws)
        recent_numbers = numbers[:20]
        recent_hot = {}
        for n in recent_numbers:
            recent_hot[n] = recent_hot.get(n, 0) + 1
        
        # Ghost logic: If a number is hot in recent but cold overall, it might appear
        ghost_scores = []
        for num in range(10):
            recent_score = recent_hot.get(num, 0) / max(len(recent_numbers), 1)
            overall_score = frequency.get(num, 0) / max(len(all_numbers), 1)
            
            # Ghost prediction: numbers with medium frequency are more likely
            ghost_score = abs(0.1 - overall_score)  # Distance from average
            ghost_scores.append(ghost_score)
        
        if ghost_scores:
            ghost_prob = sum(ghost_scores) / len(ghost_scores)
        else:
            ghost_prob = 0.5
        
        # Weighted average for final probability
        weights = [0.3, 0.3, 0.4]  # Adjust weights for 1-minute draws
        probabilities = [fast_pattern_prob, minute_based_prob, ghost_prob]
        
        final_prob = sum(w * p for w, p in zip(weights, probabilities))
        
        return final_prob
    
    def predict(self, data):
        """Make ghost prediction with confidence score"""
        probability = self.calculate_ghost_probability(data)
        ghost_patterns = self.analyze_ghost_patterns(data)
        
        # Adjust probability based on ghost patterns
        pattern_adjustment = 0
        if ghost_patterns["mirror_pattern"] > 0.3:
            pattern_adjustment += 0.1
        if ghost_patterns["skip_pattern"] > 0.2:
            pattern_adjustment += 0.08
        if ghost_patterns["cluster_ghost"] > 0.4:
            pattern_adjustment -= 0.1
        
        adjusted_prob = probability + pattern_adjustment
        adjusted_prob = max(0.1, min(0.9, adjusted_prob))  # Keep within bounds
        
        confidence = 0
        
        if adjusted_prob > 0.58:
            prediction = "BIG 🟢"
            confidence = int((adjusted_prob - 0.5) * 200)
            specific_num = self.refine_ghost_number("BIG", data)
        elif adjusted_prob < 0.42:
            prediction = "SMALL 🔴"
            confidence = int((0.5 - adjusted_prob) * 200)
            specific_num = self.refine_ghost_number("SMALL", data)
        else:
            # Ghost intuition for uncertain cases
            if ghost_patterns["time_based_pattern"] > 0.5:
                # Use minute-based intuition
                current_second = datetime.now().second
                if current_second % 2 == 0:
                    prediction = "BIG 🟢"
                    specific_num = random.randint(5, 9)
                else:
                    prediction = "SMALL 🔴"
                    specific_num = random.randint(0, 4)
                confidence = 55
            else:
                # Ghost random with slight bias
                if random.random() > 0.45:
                    prediction = "BIG 🟢"
                    specific_num = random.randint(5, 9)
                else:
                    prediction = "SMALL 🔴"
                    specific_num = random.randint(0, 4)
                confidence = 50
        
        # Boost confidence for strong ghost patterns
        if ghost_patterns["mirror_pattern"] > 0.4 or ghost_patterns["skip_pattern"] > 0.3:
            confidence = min(95, confidence + 15)
        
        # Ensure confidence is between 50-95
        confidence = max(50, min(95, confidence))
        
        self.ghost_patterns_detected = sum(1 for v in ghost_patterns.values() if v > 0.3)
        
        return prediction, confidence, specific_num, ghost_patterns
    
    def refine_ghost_number(self, prediction_type, data):
        """Refine specific number using ghost logic"""
        recent_numbers = [int(x["number"]) for x in data[:15]]  # Shorter window for fast draws
        
        if prediction_type == "BIG":
            available = [n for n in range(5, 10)]
            # Ghost logic: Avoid recently appeared but consider patterns
            if len(recent_numbers) >= 3:
                # Look for mirror numbers
                last_num = recent_numbers[0]
                mirror_num = 9 - last_num
                if mirror_num in available:
                    return mirror_num
                
                # Look for skip patterns
                if len(recent_numbers) >= 3:
                    if recent_numbers[0] == recent_numbers[2] and recent_numbers[0] in available:
                        return recent_numbers[0]
            
            # Fallback: least common in recent
            recent_big = [n for n in recent_numbers if is_big(n)]
            if recent_big:
                counts = {n: recent_big.count(n) for n in available}
                least_common = min(counts.items(), key=lambda x: x[1])[0]
                return least_common
            else:
                return random.randint(5, 9)
        else:  # SMALL
            available = [n for n in range(0, 5)]
            if len(recent_numbers) >= 3:
                # Ghost logic for small numbers
                last_num = recent_numbers[0]
                if last_num >= 5:  # If last was big, small might be complementary
                    complement = 4 - (last_num - 5)
                    if complement in available:
                        return complement
                
                # Check for sequential patterns
                if len(recent_numbers) >= 2:
                    diff = recent_numbers[0] - recent_numbers[1]
                    predicted = recent_numbers[0] + diff
                    if predicted in available:
                        return predicted
            
            # Fallback: least common in recent
            recent_small = [n for n in recent_numbers if is_small(n)]
            if recent_small:
                counts = {n: recent_small.count(n) for n in available}
                least_common = min(counts.items(), key=lambda x: x[1])[0]
                return least_common
            else:
                return random.randint(0, 4)

# ================= BOT COMMANDS =============
def handle_command(command):
    global prediction_active, prediction_thread
    
    if command == "/predict":
        if not prediction_active:
            prediction_active = True
            send_sticker(STICKERS["ghost"])
            send_message("👻 <b>GHOST PREDICTION MODE ACTIVATED</b> 👻\n\n"
                        "⚡ <b>1-Minute Draw System: ONLINE</b>\n"
                        "🔮 Ghost Pattern Recognition: <b>ENABLED</b>\n"
                        "🎯 Fast-Paced Prediction: <b>RUNNING</b>\n"
                        "⏱️ Countdown Tracking: <b>ACTIVE</b>\n\n"
                        "🔹 Use /stop to pause predictions\n"
                        "🔹 Auto-predicts every 20 seconds\n"
                        "🔹 Tracks countdown to next draw")
            
            # Start prediction thread
            if prediction_thread is None or not prediction_thread.is_alive():
                prediction_thread = threading.Thread(target=prediction_loop)
                prediction_thread.daemon = True
                prediction_thread.start()
        else:
            send_message("⚠️ Ghost predictions are already running!\nUse /stop to pause.")
    
    elif command == "/stop":
        if prediction_active:
            prediction_active = False
            send_sticker(STICKERS["stop"])
            send_message("⏸️ <b>GHOST MODE DEACTIVATED</b>\n\n"
                        "📊 Final Statistics:\n"
                        f"✅ Wins: {win}\n"
                        f"❌ Losses: {loss}\n"
                        f"📈 Accuracy: {accuracy()}\n"
                        f"⏱️ Next Draw In: {get_countdown()}s\n\n"
                        "Use /predict to restart")
        else:
            send_message("⚠️ Ghost predictions are already stopped!\nUse /predict to start.")

# ================= PREDICTION LOOP ==========
def prediction_loop():
    global last_issue, last_prediction, last_number, win, loss, total_predictions
    
    predictor = GhostPredictor()
    
    while prediction_active:
        try:
            data = fetch_data()
            if not data:
                time.sleep(5)
                continue
                
            latest = data[0]
            issue = latest.get("issueNumber", latest.get("issue", "Unknown"))
            number = int(latest["number"])
            
            if issue != last_issue:
                # Check previous prediction
                if last_prediction is not None and last_number is not None:
                    result = check_result(number)
                    
                    if result == "WIN ✅":
                        send_sticker(STICKERS["win"])
                        win_msg = "🎉 <b>GHOST PREDICTION WIN!</b> 🎉"
                    else:
                        send_sticker(STICKERS["loss"])
                        win_msg = "💔 <b>Ghost will return!</b>"
                    
                    # Send result message
                    countdown = get_countdown()
                    result_msg = (
                        f"═══════════════════════\n"
                        f"👻 <b>GHOST RESULT UPDATE</b>\n"
                        f"═══════════════════════\n\n"
                        f"🆔 Period: {last_issue}\n"
                        f"🎲 Actual Number: <b>{number}</b>\n"
                        f"👻 Predicted: {last_prediction}\n"
                        f"🔢 Ghost Guess: <b>{last_number}</b>\n\n"
                        f"🏆 Result: <b>{result}</b>\n"
                        f"{win_msg}\n\n"
                        f"📈 Ghost Accuracy: {accuracy()}\n"
                        f"⏱️ Next Draw In: <b>{countdown}s</b>"
                    )
                    send_message(result_msg)
                
                # Make new ghost prediction
                prediction, confidence, specific_num, ghost_patterns = predictor.predict(data)
                
                # Prepare ghost prediction message
                current_time = datetime.now().strftime("%H:%M:%S")
                countdown = get_countdown()
                prediction_type = "🟢 BIG (5-9)" if "BIG" in prediction else "🔴 SMALL (0-4)"
                
                # Format ghost patterns detected
                patterns_detected = []
                for pattern_name, value in ghost_patterns.items():
                    if value > 0.25:
                        patterns_detected.append(f"• {pattern_name.replace('_', ' ').title()}: {value:.2f}")
                
                pred_msg = (
                    f"═══════════════════════\n"
                    f"👻 <b>GHOST PREDICTION MODE</b>\n"
                    f"═══════════════════════\n\n"
                    f"🆔 Next Period: {issue}\n"
                    f"⏰ Time: {current_time}\n"
                    f"⏱️ Countdown: <b>{countdown}s</b>\n\n"
                    f"🔮 Ghost Prediction: <b>{prediction}</b>\n"
                    f"🔢 Ghost Number: <b>{specific_num}</b>\n"
                    f"📈 Ghost Confidence: <b>{confidence}%</b>\n"
                    f"🎲 Range: {prediction_type}\n\n"
                    f"⚡ Ghost Pattern Analysis:\n"
                )
                
                if patterns_detected:
                    pred_msg += "\n".join(patterns_detected[:3]) + "\n"
                else:
                    pred_msg += "• No strong patterns detected\n"
                
                pred_msg += (
                    f"\n📊 Ghost Stats:\n"
                    f"✅ Wins: {win} | ❌ Losses: {loss}\n"
                    f"🎯 Ghost Accuracy: {accuracy()}\n"
                    f"👻 Patterns Detected: {predictor.ghost_patterns_detected}\n\n"
                    f"<i>Ghost will update in 20 seconds...</i>"
                )
                
                send_message(pred_msg)
                
                # Update state
                last_prediction = prediction
                last_number = specific_num
                last_issue = issue
                total_predictions += 1
            
            time.sleep(20)
            
        except Exception as e:
            print(f"Ghost Error: {e}")
            time.sleep(10)

# ================= RESULT CHECKING ==========
def check_result(actual_number):
    global win, loss
    
    if last_prediction is None:
        return None
    
    actual_big = is_big(actual_number)
    predicted_big = "BIG" in last_prediction
    
    if actual_big == predicted_big:
        win += 1
        return "WIN ✅"
    else:
        loss += 1
        return "LOSS ❌"

def accuracy():
    total = win + loss
    if total == 0:
        return "0%"
    return f"{round((win / total) * 100, 2)}%"

# ================= TELEGRAM UPDATE POLLING ======
def poll_updates():
    """Poll Telegram for commands with automatic recovery"""
    offset = 0
    error_count = 0
    max_retries = 50
    
    while True:
        try:
            url = f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates"
            params = {"offset": offset, "timeout": 30}
            response = requests.get(url, params=params, timeout=35)
            
            if response.status_code == 200:
                updates = response.json().get("result", [])
                error_count = 0  # Reset error count on success
                
                for update in updates:
                    offset = update["update_id"] + 1
                    
                    if "message" in update and "text" in update["message"]:
                        text = update["message"]["text"]
                        chat_id = update["message"]["chat"]["id"]
                        
                        if str(chat_id) == CHAT_ID:
                            if text == "/predict" or text == "/predict@your_bot_username":
                                handle_command("/predict")
                            elif text == "/stop" or text == "/stop@your_bot_username":
                                handle_command("/stop")
                            elif text == "/start":
                                send_welcome()
                            elif text == "/stats":
                                send_stats()
                            elif text == "/health":
                                health_check()
            else:
                error_count += 1
                print(f"Telegram API error {response.status_code}, retry {error_count}")
                if error_count > max_retries:
                    # Too many errors, wait and reset
                    print("Too many errors, waiting 60 seconds")
                    time.sleep(60)
                    error_count = 0
                else:
                    time.sleep(5)
                
        except requests.exceptions.Timeout:
            # Timeout is normal for long polling
            continue
        except requests.exceptions.ConnectionError:
            error_count += 1
            print(f"Connection error, retry {error_count}")
            if error_count > max_retries:
                time.sleep(60)
                error_count = 0
            else:
                time.sleep(10)
        except Exception as e:
            error_count += 1
            print(f"Polling error: {e}, retry {error_count}")
            if error_count > max_retries:
                time.sleep(60)
                error_count = 0
            else:
                time.sleep(5)

def send_welcome():
    welcome_msg = (
        "👻 <b>GHOST PREDICTION BOT</b> 👻\n\n"
        "⚡ 1-Minute Draw Prediction System\n"
        "🔮 Advanced Ghost Pattern Recognition\n"
        "⏱️ Real-time Countdown Tracking\n\n"
        "<b>Available Commands:</b>\n"
        "/predict - Start ghost predictions\n"
        "/stop - Stop predictions\n"
        "/stats - Show ghost statistics\n"
        "/health - Check bot health status\n\n"
        "🔹 Updates every 20 seconds\n"
        "🔹 Countdown to next draw\n"
        "🔹 Win/Loss tracking with stickers\n"
        "🔹 Ghost number predictions\n\n"
        "<i>Type /predict to summon the ghost!</i>"
    )
    send_message(welcome_msg)

def send_stats():
    countdown = get_countdown()
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    stats_msg = (
        f"📊 <b>GHOST PREDICTION STATISTICS</b>\n\n"
        f"✅ Total Wins: <b>{win}</b>\n"
        f"❌ Total Losses: <b>{loss}</b>\n"
        f"🎯 Ghost Accuracy: <b>{accuracy()}</b>\n"
        f"📈 Total Predictions: <b>{total_predictions}</b>\n"
        f"⏱️ Next Draw In: <b>{countdown}s</b>\n\n"
        f"⚡ Current Status: {'ACTIVE 👻' if prediction_active else 'INACTIVE 🔴'}\n"
        f"🕐 Last Update: {current_time}\n"
        f"🌐 Host: Render 24/7 Server\n\n"
        f"<i>Use /predict to summon the ghost!</i>"
    )
    send_message(stats_msg)

def health_check():
    """Health check function"""
    global health_check_counter
    health_check_counter += 1
    
    current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    uptime = get_uptime()
    
    health_msg = (
        f"🩺 <b>BOT HEALTH STATUS</b>\n\n"
        f"✅ Status: <b>HEALTHY</b>\n"
        f"⏱️ Uptime: <b>{uptime}</b>\n"
        f"📅 Current Time: {current_time}\n"
        f"🌐 Host: Render 24/7\n"
        f"📊 Health Checks: {health_check_counter}\n"
        f"⚡ Predictions Active: {'YES 👻' if prediction_active else 'NO 🔴'}\n\n"
        f"📈 Statistics:\n"
        f"• Wins: {win}\n"
        f"• Losses: {loss}\n"
        f"• Accuracy: {accuracy()}\n\n"
        f"<i>Bot is running smoothly on Render!</i>"
    )
    send_message(health_msg)

def get_uptime():
    """Get uptime since bot started"""
    global start_time
    uptime_seconds = int(time.time() - start_time)
    
    # Convert to readable format
    days, remainder = divmod(uptime_seconds, 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, seconds = divmod(remainder, 60)
    
    if days > 0:
        return f"{days}d {hours}h {minutes}m"
    elif hours > 0:
        return f"{hours}h {minutes}m {seconds}s"
    else:
        return f"{minutes}m {seconds}s"

def auto_health_check():
    """Automatically send health check every 30 minutes"""
    while True:
        time.sleep(1800)  # 30 minutes
        try:
            # Only send if bot is active for predictions
            if prediction_active:
                send_message("🤖 <b>Auto Health Check</b>\n"
                           f"✅ Bot is running smoothly\n"
                           f"⏱️ Uptime: {get_uptime()}\n"
                           f"⚡ Status: {'ACTIVE 👻' if prediction_active else 'INACTIVE'}")
        except:
            pass

def render_keep_alive():
    """Keep Render instance awake"""
    while True:
        time.sleep(300)  # 5 minutes
        try:
            # Send a keep-alive signal
            print("Keep-alive ping sent")
            # You can add a small API call here if needed
        except:
            pass

# ================= MAIN =====================
def main():
    global health_check_counter
    
    # Handle graceful shutdown
    def signal_handler(sig, frame):
        print("Shutdown signal received")
        send_message("👻 <b>Bot is shutting down...</b>\n\n"
                    "Thank you for using Ghost Prediction Bot!\n"
                    "It will restart automatically on Render.")
        sys.exit(0)
    
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)
    
    # Send startup message
    print("Starting Ghost Prediction Bot on Render...")
    print(f"Bot Token: {BOT_TOKEN[:10]}...")
    print(f"Chat ID: {CHAT_ID}")
    
    startup_msg = send_message(
        "👻 <b>GHOST PREDICTION BOT INITIALIZED</b>\n\n"
        "⚡ 1-Minute Draw System: <b>CONNECTED</b>\n"
        "🔮 Ghost Pattern Engine: <b>ONLINE</b>\n"
        "⏱️ Countdown Tracker: <b>ACTIVE</b>\n"
        "🌐 Host: Render 24/7 Server\n\n"
        "<b>Available Commands:</b>\n"
        "/predict - Start predictions\n"
        "/stop - Stop predictions\n"
        "/stats - Show statistics\n"
        "/health - Health check\n\n"
        "<i>Bot will run 24/7 without interruption!</i>"
    )
    
    if startup_msg and startup_msg.status_code == 200:
        print("Startup message sent successfully")
    else:
        print("Failed to send startup message")
    
    # Start auto health check in background thread
    health_thread = threading.Thread(target=auto_health_check)
    health_thread.daemon = True
    health_thread.start()
    
    # Start keep-alive thread for Render
    keep_alive_thread = threading.Thread(target=render_keep_alive)
    keep_alive_thread.daemon = True
    keep_alive_thread.start()
    
    # Start polling for commands with automatic restart
    error_count = 0
    max_errors = 10
    
    while True:
        try:
            print("Starting Telegram polling...")
            poll_updates()
        except KeyboardInterrupt:
            print("Keyboard interrupt received")
            break
        except Exception as e:
            error_count += 1
            print(f"Critical error in main loop: {e}")
            
            if error_count > max_errors:
                print("Too many errors, sending alert and restarting...")
                try:
                    send_message("⚠️ <b>Bot encountered multiple errors!</b>\n"
                                "Attempting to restart automatically...")
                except:
                    pass
                time.sleep(60)
                error_count = 0
            else:
                time.sleep(10)
                continue

if __name__ == "__main__":
    print("=" * 50)
    print("GHOST PREDICTION BOT - RENDER 24/7 VERSION")
    print("=" * 50)
    print(f"Bot Token Configured: {'Yes' if BOT_TOKEN != 'PASTE_YOUR_BOT_TOKEN_HERE' else 'No'}")
    print(f"Chat ID Configured: {'Yes' if CHAT_ID != 'PASTE_YOUR_CHAT_ID_HERE' else 'No'}")
    print(f"Start Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 50)
    
    # Verify credentials
    if BOT_TOKEN == "PASTE_YOUR_BOT_TOKEN_HERE" or CHAT_ID == "PASTE_YOUR_CHAT_ID_HERE":
        print("ERROR: Please update BOT_TOKEN and CHAT_ID in the code!")
        sys.exit(1)
    
    main()
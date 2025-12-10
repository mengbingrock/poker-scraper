import json
import time
import re
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.common.exceptions import StaleElementReferenceException, ElementClickInterceptedException



def parse_action_line(line):
    # Normalize multiline button text to single line
    line = line.replace("\n", " ").strip()
    
    # Format: "# 2 Gemini 2.5 Pro BET $ 50.00 • preflop"
    # Or: "# 0 DeepSeek R1 FOLD • preflop"
    # Or: "# kimi POSTS SMALL BLIND $10.00 • blinds"
    
    if "•" not in line:
        return None
        
    parts = line.split("•")
    left_part = parts[0].strip()
    stage = parts[1].strip().lower().replace(" ", "_") # "preflop", "flop", "turn", "river", "blinds"
    
    # Regex for left part with expanded action patterns
    # Include multi-word actions like "POSTS SMALL BLIND", "POSTS BIG BLIND", "POSTS ANTE"
    actions_pattern = r'(FOLD|BET|CALL|CHECK|RAISE|ALL-IN|WIN|POSTS\s+SMALL\s+BLIND|POSTS\s+BIG\s+BLIND|POSTS\s+ANTE|POSTS|MUCKS|ANTE)'
    match = re.search(f'(.*?)\\s+({actions_pattern})(.*)', left_part, re.IGNORECASE)
    
    if match:
        player_part = match.group(1).strip() # "# 2 Gemini 2.5 Pro" or "# kimi"
        action = match.group(3).strip().upper()      # "BET" or "POSTS SMALL BLIND"
        amount_part = match.group(4).strip() if len(match.groups()) >= 4 else "" # "$ 50.00"
        
        # Clean player part: remove leading "# \d+ " or just "# " for blind actions
        player_match = re.search(r'#\s*\d*\s*(.+)', player_part)
        if player_match:
            player = player_match.group(1).strip()
        else:
            player = player_part.lstrip('#').strip()
        
        # Clean amount
        amount = None
        if amount_part:
            # remove $ and ,
            amt_clean = re.sub(r'[$,]', '', amount_part).strip()
            try:
                amount = float(amt_clean)
            except:
                pass
        
        # Normalize action text
        action_normalized = action.replace("  ", " ").strip()
        if "POSTS SMALL BLIND" in action_normalized:
            action_title = "Posts SB"
        elif "POSTS BIG BLIND" in action_normalized:
            action_title = "Posts BB"
        elif "POSTS ANTE" in action_normalized:
            action_title = "Posts Ante"
        else:
            action_title = action_normalized.title()
                
        return {
            "player": player,
            "action": action_title,
            "amount": amount,
            "stage": stage,
            "position": "" 
        }
        
    return None

def build_structured_hand(hand_data: dict) -> dict:
    """
    Parses the collected action lines into structured dict.
    """
    action_lines = hand_data.get("action_log", [])
    summary_text = hand_data.get("details_text", "") # This should now contain the summary card text
    community_cards = hand_data.get("community_cards", {"flop": [], "turn": None, "river": None})
    
    structured = {
        "hand_id": hand_data.get("hand_id"),
        "summary": hand_data.get("summary"),
        "blinds": [],
        "pre_flop": {"actions": []},
        "flop": {"community_cards": community_cards.get("flop", []), "actions": []},
        "turn": {"community_card": community_cards.get("turn"), "actions": []},
        "river": {"community_card": community_cards.get("river"), "actions": []},
        "summary_block": {},
        "raw_log": action_lines
    }
    
    # Extract Blinds from summary text if available
    # Example: "Blinds: $10/$20"
    blinds_match = re.search(r'Blinds: \$(\d+)/\$(\d+)', summary_text)
    if blinds_match:
        sb_amount = float(blinds_match.group(1))
        bb_amount = float(blinds_match.group(2))
        structured["summary_block"]["blinds_info"] = f"SB: {sb_amount}, BB: {bb_amount}"
        # We could try to infer players from the SB/BB markers in text, but it's hard without explicit lines
        
    for line in action_lines:
        parsed = parse_action_line(line)
        if not parsed:
            continue
            
        stage = parsed['stage']
        
        # Map stage to dict key
        if stage == "blinds":
            # Add to blinds list with player and amount info
            structured["blinds"].append(parsed)
        elif "pre" in stage: # preflop
            structured["pre_flop"]["actions"].append(parsed)
        elif "flop" in stage:
            structured["flop"]["actions"].append(parsed)
        elif "turn" in stage:
            structured["turn"]["actions"].append(parsed)
        elif "river" in stage:
            structured["river"]["actions"].append(parsed)
        else:
            pass
            
    return structured


def debug_print_hand(hand_data: dict) -> None:
    """Pretty-print raw hand data and the structured scaffold for debugging."""
    print("  --- Parsed Hand Data (raw) ---")
    print(json.dumps(hand_data, ensure_ascii=False, indent=2))
    print("  --- Structured hand_history ---")
    structured = hand_data.get("structured")
    print(json.dumps(structured, ensure_ascii=False, indent=2))
    print("  -------------------------------")

def scrape_poker_history():
    # Initialize WebDriver
    options = webdriver.ChromeOptions()
    # options.add_argument('--headless')  # Uncomment to run in background
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    
    base_url = "https://pokerbattle.ai/hand-history"
    driver.get(base_url)
    driver.maximize_window() # Maximizing helps avoid click interceptions
    
    all_hands_data = []
    max_hands_to_scrape = 2  # limit for quick debugging
    scraped_count = 0
    
    try:
        # Wait for the main page to load
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.TAG_NAME, "body"))
        )
        
        # Selector for the Sidebar Items
        # Target the clickable BUTTONS specifically using string value (.)
        # This handles cases where text is split across children.
        sidebar_item_xpath = "//button[contains(., 'Hand #') and contains(., 'Pot:')]"
        
        # Selector for the Main Content Header (to verify clicks)
        main_header_xpath = "//h2[contains(text(), 'Hand #')]"
        
        page_num = 1
        while True:
            print(f"--- Processing Page {page_num} ---")
            
            # 1. Find all sidebar items on the current page
            # We wait a moment to ensure the list is rendered
            time.sleep(2)
            sidebar_items = driver.find_elements(By.XPATH, sidebar_item_xpath)
            
            if not sidebar_items:
                print("No hands found on this page. (Check selectors if page is loaded)")
                break
            
            print(f"Found {len(sidebar_items)} hands on this page.")

            # 2. Iterate through hands
            for i in range(len(sidebar_items)):
                try:
                    # Re-find items to avoid StaleElementReferenceException
                    items = driver.find_elements(By.XPATH, sidebar_item_xpath)
                    if i >= len(items): break
                    
                    current_item = items[i]
                    
                    # Scroll item into center view to ensure it's clickable
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", current_item)
                    time.sleep(0.5) # Slight pause for scroll to settle
                    
                    # Extract ID for verification
                    summary_text = current_item.text
                    hand_id_match = re.search(r"Hand #\s*(\d+)", summary_text)
                    hand_id = hand_id_match.group(1) if hand_id_match else "Unknown"
                    
                    # Click the item
                    # We try a standard click, then a JS click fallback
                    try:
                        current_item.click()
                    except (ElementClickInterceptedException, StaleElementReferenceException):
                        driver.execute_script("arguments[0].click();", current_item)
                    
                    # Selector for the content area
                    # We want the entire main column which might contain multiple cards (Table, Log, etc.)
                    content_xpath = "//div[contains(@class, 'lg:col-span-9')]"
                    
                    # Wait for the Main Header to update to the new Hand ID
                    # This confirms the page has actually changed content
                    if hand_id != "Unknown":
                        try:
                            # 1. Wait for header update
                            WebDriverWait(driver, 8).until(
                                EC.text_to_be_present_in_element((By.XPATH, main_header_xpath), hand_id)
                            )
                            # 2. Wait for content to NOT be the placeholder "Select a hand..."
                            # This ensures the details have loaded
                            WebDriverWait(driver, 8).until_not(
                                EC.text_to_be_present_in_element((By.XPATH, content_xpath), "Select a hand")
                            )
                        except Exception:
                            print(f"  Warning: Header/Content didn't update for Hand #{hand_id}, scraping anyway...")
                    
                    # Extra wait for content to fully load
                    time.sleep(1)

                    # --- Scrape Data ---
                    hand_data = {
                        "hand_id": hand_id,
                        "summary": summary_text,
                        "details_text": "",
                        "action_log": [], # Placeholder for future parsing
                        "community_cards": {"flop": [], "turn": None, "river": None}
                    }
                    
                    try:
                        # Find the main content container
                        # The ACTION BUTTONS are usually below the main card or in a sibling container.
                        # We will look for ALL buttons that contain the dot separator "•" which is characteristic of the logs.
                        # Button text format: "# 0 DeepSeek R1 FOLD • preflop"
                        
                        # Extract blind actions first (they don't have • separator)
                        blind_actions = []
                        try:
                            # Find blind action divs in the Blinds section
                            blind_divs = driver.find_elements(By.XPATH, 
                                "//div[contains(@class, 'text-sm') and contains(@class, 'bg-gray-800') and contains(@class, 'rounded') and (contains(., 'Posts Small Blind') or contains(., 'Posts Big Blind') or contains(., 'Posts Ante'))]"
                            )
                            
                            for div in blind_divs:
                                text = div.text.strip()
                                if text:
                                    # Format: "player\nposition\ntime\naction\namount\npot"
                                    # Convert to single line for consistency with other actions
                                    lines = [line.strip() for line in text.split('\n') if line.strip()]
                                    if len(lines) >= 4:
                                        player = lines[0]
                                        position = lines[1] if len(lines) > 1 else ""
                                        action_text = None
                                        amount = None
                                        
                                        # Find the action line (Posts Small Blind, Posts Big Blind, Posts Ante)
                                        for line in lines:
                                            if 'Posts' in line:
                                                action_text = line
                                            elif line.startswith('$'):
                                                amount = line
                                        
                                        if action_text:
                                            # Format as "# player ACTION amount • blinds"
                                            formatted = f"# {player} {action_text.upper()} {amount if amount else ''} • blinds"
                                            blind_actions.append(formatted)
                                            
                        except Exception as e:
                            print(f"  Warning: Could not extract blind actions: {e}")
                        
                        # Extract regular actions (with • separator)
                        log_buttons = driver.find_elements(By.XPATH, "//button[contains(., '•')]")
                        
                        action_lines = blind_actions  # Start with blind actions
                        for btn in log_buttons:
                            text = btn.text
                            if text:
                                action_lines.append(text)
                                
                        hand_data["action_log"] = action_lines
                        hand_data["details_text"] = "\n".join(action_lines) # For debug
                        
                        # Extract community cards
                        # Cards are displayed as images with alt="Card [XY]" format
                        # where X = rank (A,K,Q,J,T,9,8,7,6,5,4,3,2) and Y = suit (s,h,d,c)
                        try:
                            # Find all card images
                            card_images = driver.find_elements(By.XPATH, "//img[starts-with(@alt, 'Card [')]")
                            
                            # Extract card notations and deduplicate (same cards appear multiple times)
                            cards_seen = []
                            unique_cards = []
                            
                            for img in card_images:
                                alt_text = img.get_attribute('alt')
                                if alt_text and alt_text.startswith('Card ['):
                                    # Extract card notation from "Card [9d]" -> "9d"
                                    card_match = re.search(r'Card \[([^\]]+)\]', alt_text)
                                    if card_match:
                                        card_notation = card_match.group(1)
                                        # Only add unique cards in order they appear
                                        if card_notation not in cards_seen:
                                            cards_seen.append(card_notation)
                                            unique_cards.append(card_notation)
                            
                            # Assign cards to flop/turn/river based on poker rules
                            # Standard poker: flop = 3 cards, turn = 1 card, river = 1 card
                            if len(unique_cards) >= 3:
                                hand_data["community_cards"]["flop"] = unique_cards[:3]
                            if len(unique_cards) >= 4:
                                hand_data["community_cards"]["turn"] = unique_cards[3]
                            if len(unique_cards) >= 5:
                                hand_data["community_cards"]["river"] = unique_cards[4]
                            
                            print(f"  Extracted {len(unique_cards)} community cards: {unique_cards}")
                                
                        except Exception as e:
                            print(f"  Warning: Could not extract community cards: {e}")
                        
                    except Exception as e:
                        print(f"  Error getting content: {e}")
                        # Fallback
                        hand_data["details_text"] = driver.find_element(By.TAG_NAME, "body").text[:5000]
                    
                    # Build structured scaffold and attach
                    hand_data["structured"] = build_structured_hand(hand_data)
                    
                    # Print parsed data while running
                    debug_print_hand(hand_data)
                    
                    all_hands_data.append(hand_data)
                    print(f"  [{i+1}/{len(sidebar_items)}] Scraped Hand #{hand_id}")
                    scraped_count += 1
                    if scraped_count >= max_hands_to_scrape:
                        print(f"Reached debug limit of {max_hands_to_scrape} hands. Stopping.")
                        raise StopIteration  # exit both loops
                    
                except Exception as e:
                    print(f"  Error scraping hand at index {i}: {e}")
                    continue
                except StopIteration:
                    # Bubble up to outer loop to stop early
                    raise

            # --- Pagination: Click 'Next' ---
            try:
                # Look for the 'Next' button (using the arrow symbol ›)
                next_btns = driver.find_elements(By.XPATH, "//button[contains(text(), '›')]")
                
                if next_btns and next_btns[0].is_enabled():
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", next_btns[0])
                    next_btns[0].click()
                    page_num += 1
                    print("Navigating to next page...")
                    time.sleep(3) # Wait for next page load
                else:
                    print("No enabled 'Next' button found. Finished.")
                    break
                
            except Exception as e:
                print(f"Pagination error: {e}")
                break
            
            # Stop outer loop if debug limit reached
            if scraped_count >= max_hands_to_scrape:
                break
                
    finally:
        driver.quit()
        
    # Save to JSON file
    with open('poker_history_full.json', 'w', encoding='utf-8') as f:
        json.dump(all_hands_data, f, indent=4, ensure_ascii=False)
    print(f"Successfully saved {len(all_hands_data)} hands to poker_history_full.json")

if __name__ == "__main__":
    scrape_poker_history()
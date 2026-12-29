import time
import RPi.GPIO as GPIO
import ControllerInterface as ci
import DetectorInterface as di

GPIO.setmode(GPIO.BCM)

# Setup GPIO pins for all players
# [Hit, Stay, LED]
pin_assignment = {
    "P1": [12, 13, 21],
    "P2": [14, 15, 19],
    "P3": [16, 17, 20]
}

# Intialize all pins
for player, pins in pin_assignment.items():
    GPIO.setup(pins[0], GPIO.IN, pull_up_down=GPIO.PUD_UP)
    GPIO.setup(pins[1], GPIO.IN, pull_up_down=GPIO.PUD_UP)
    GPIO.setup(pins[2], GPIO.OUT)
    GPIO.output(pins[2], GPIO.LOW)

# Define which player spots are in use
active_players = [1]
stair = (.25, .2)

# Initialize card storage for each player
player_cards = {f"P{n}": [] for n in active_players}
dealer_cards = []

def total(cards):
    value = 0
    aces = 0

    for card in cards:
        if card in ['J', 'Q', 'K']:
            value += 10
        elif card == 'A':
            aces += 1
        else:
            value += int(card)

    for _ in range(aces):
        if value + 11 <= 21:
            value += 11
        else:
            value += 1

    return value

if __name__ == "__main__":
    controller = ci.BlackjackSerialController()
    detector = di.BlackjackCardDetector()
    try:
        if controller.connect():
            try:    
                time.sleep(0.1)
                detector.connect()
                time.sleep(0.1)

                # Start sequence
                controller.aux_power_on()
                controller.servo_up()
                time.sleep(.5)
                controller.home()
                controller.clean_cup()
                
                # Initial deal
                num_cards = 2
                for i in range(num_cards):
                    for player in active_players:
                        controller.move_to(controller.deck_position)
                        controller.deal_up_to(controller.scan_position)
                        rank, offset, angle = detector.get_card()
                        player_cards[f"P{player}"].append(rank)
                        controller.move_to_scan(offset)
                        x, y = controller.player_positions[f"P{player}"]
                        n = len(player_cards[f"P{player}"])
                        drop_spot = (x - (n * stair[0]), y - (n * stair[1]))
                        controller.move_fliped(drop_spot)
                        controller.clean_cup()
                    if i == num_cards-1:
                        controller.move_to(controller.deck_position)
                        controller.deal_dealer_down()
                        controller.move_to(controller.deck_position)
                    else:
                        controller.move_to(controller.deck_position)
                        controller.deal_up_to(controller.scan_position)
                        rank, offset, angle = detector.get_card()
                        dealer_cards.append(rank)
                        controller.move_to_scan(offset)
                        controller.move_fliped(controller.dealer_position)
                        controller.clean_cup()
                        
                for player in active_players:
                    players_cards = player_cards[f"P{player}"]
                    if total(player_cards[f"P{player}"]) < 21:
                        print(f"Player {player} has {players_cards}")
                    
                # Hit loop
                for player in active_players:
                    GPIO.output(pin_assignment[f"P{player}"][2], GPIO.HIGH)
                    while GPIO.input(pin_assignment[f"P{player}"][1]) == GPIO.HIGH:
                        players_cards = player_cards[f"P{player}"]
                        player_total = total(players_cards)
                        if player_total < 21:
                            if GPIO.input(pin_assignment[f"P{player}"][0]) == GPIO.LOW:
                                print(f"Player {player} hits")
                                GPIO.output(pin_assignment[f"P{player}"][2], GPIO.LOW)
                                controller.deal_up_to(controller.scan_position)
                                rank, offset, angle = detector.get_card()
                                player_cards[f"P{player}"].append(rank)
                                controller.move_to_scan(offset)
                                x, y = controller.player_positions[f"P{player}"]
                                n = len(player_cards[f"P{player}"])
                                drop_spot = (x - (n * stair[0]), y - (n * stair[1]))
                                controller.move_fliped(drop_spot)
                                controller.clean_cup()
                                controller.move_to(controller.deck_position)
                                GPIO.output(pin_assignment[f"P{player}"][2], GPIO.HIGH)
                                print(f"Player {player} has {players_cards}")
                        elif player_total == 21:
                            print(f"Player {player} Blackjack with {players_cards}!")
                            break
                        else:
                            print(f"Player {player} bust with {players_cards}")
                            break
                    if total(players_cards) < 21:
                        print(f"Player {player} stands on {players_cards}")
                    GPIO.output(pin_assignment[f"P{player}"][2], GPIO.LOW)

                controller.flip_dealer()
                rank, offset, suit = detector.get_card()
                dealer_cards.append(rank)
                controller.move_to_scan(offset)
                controller.return_dealer()
                controller.move_to(controller.deck_position)
                
                dealer_wins = True
                for player in active_players:
                    if total(player_cards[f"P{player}"]) < 21:
                        dealer_wins = False
                
                while total(dealer_cards) < 17 and not dealer_wins:
                    controller.deal_up_to(controller.scan_position)
                    rank, offset, angle = detector.get_card()
                    dealer_cards.append(rank)
                    controller.move_to_scan(offset)
                    x, y = controller.dealer_position
                    n = len(dealer_cards)-1
                    drop_spot = (x - (n * stair[0]), y - (n * stair[1]))
                    controller.move_fliped(drop_spot)
                    controller.clean_cup()
                    controller.move_to(controller.deck_position)

                if total(dealer_cards) < 21:
                    print(f"Dealer has {dealer_cards} for a total of {total(dealer_cards)}")
                    for player in active_players:
                        players_cards = player_cards[f"P{player}"]
                        if total(players_cards) < 21:
                            if total(players_cards) > total(dealer_cards):
                                print(f"Player {player} has a total of {total(players_cards)} and wins")
                            elif total(players_cards) == total(dealer_cards):
                                print(f"Player {player} a total of {total(players_cards)} and ties dealer")
                            else:
                                print(f"Player {player} has a total of {total(players_cards)} and loses")
                elif total(dealer_cards) == 21:
                    print(f"Dealer has {dealer_cards} for a Blackjack")
                else:
                    print(f"Dealer has {dealer_cards} and bust with {total(dealer_cards)}")

                for player, pin in pin_assignment.items():
                    GPIO.output(pin[2], GPIO.LOW)

                controller.aux_power_off()
                detector.close()

            finally:
                GPIO.cleanup()
                
    except KeyboardInterrupt:
        print("\nOperation cancelled")
    finally:
        controller.close()

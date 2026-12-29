import serial
import time
from serial.tools import list_ports

class BlackjackSerialController:
    def __init__(self, port=None, baudrate=9600, timeout=20, drop_height = 2.8, dealer_position = [10, 2],
                 scan_position = [6.5, 4.5], wipe_position = [5, 0], shuffler_position = [18, 2],
                 deck_position = [2.2, 1.95],player_positions = {"P1":[2, 9],
                                                                 "P2":[10, 9],
                                                                 "P3":[18, 9]}):
        self.ser = None
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.drop_height = drop_height
        self.dealer_position = dealer_position
        self.scan_position = scan_position
        self.wipe_position = wipe_position
        self.shuffler_position = shuffler_position
        self.deck_position = deck_position
        self.player_positions = player_positions
        
    def connect(self):
        """Connect to the specified serial port"""
        if not self.port:
            self.port = self.select_port()
            
        try:
            self.ser = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=self.timeout
            )
            print(f"Connected to {self.port}")
            return True
        except Exception as e:
            print(f"Failed to connect to {self.port}: {e}")
            return False
    
    def select_port(self):
        """List and select available serial ports"""
        ports = list_ports.comports()
        if not ports:
            raise Exception("No serial ports found!")
            
        print("\nAvailable ports:")
        for i, port in enumerate(ports, 1):
            print(f"{i}. {port.device}: {port.description}")
            
        while True:
            try:
                choice = int(input("Select port number: ")) - 1
                if 0 <= choice < len(ports):
                    return ports[choice].device
                print("Invalid selection")
            except ValueError:
                print("Please enter a number")
    
    def send_command(self, command, expected_response=None, delay=0.1):
        """Send command and wait for response"""
        if not self.ser or not self.ser.is_open:
            raise Exception("Serial port not connected")
            
        try:
            # Send command
            self.ser.write(f"{command}\r\n".encode())
            #print(f"Sent: {command}")
            
            # If no response expected, just delay
            if expected_response is None:
                time.sleep(delay)
                return True
                
            # Wait for expected response
            start_time = time.time()
            while time.time() - start_time < self.timeout:
                if self.ser.in_waiting:
                    response = self.ser.readline().decode().strip()
                    #print(f"Received: {response}")
                    if expected_response in response:
                        return True
                time.sleep(0.01)
                
            raise Exception(f"Timeout waiting for '{expected_response}'")
            
        except Exception as e:
            print(f"Command failed: {e}")
            return False
    
    # Command functions
    def aux_power_on(self):
        return self.send_command("M600")
    
    def aux_power_off(self):
        return self.send_command("M601")
    
    def home(self):
        return (self.send_command("G90") and 
                self.send_command("G101", expected_response = "Homing Complete") and
                self.send_command("G54"))
    
    def move_to(self, pos):
        x, y = pos
        return (self.send_command(f"G1 X{x:.5f} Y{y:.5f}", expected_response="Motion Complete"))
    
    def move_to_scan(self, offset = (0, 0)):
        cam_offset_x, cam_offset_y = (-0.35, 2)
        x = offset[0] + cam_offset_x
        y = offset[1] + cam_offset_y
        self.send_command("G91")
        self.send_command(f"G1 X{x:.4f} Y{y:.4f}", expected_response="Motion Complete")
        self.send_command("G90")
        return
    
    def flip_dealer(self):
        self.send_command("G1 X12 Y2", expected_response="Motion Complete")
        self.send_command("G1 Z1", expected_response="Motion Complete") 
        self.send_command("G100", expected_response="Probing Complete")
        self.send_command("M200", expected_response="Suction pump on") 
        self.send_command("G1 Z0", expected_response="Motion Complete")
        x, y = self.scan_position
        self.send_command(f"G1 X{x} Y{y}", expected_response="Motion Complete")
        self.send_command("M210", expected_response="Servo set to down position")
        time.sleep(.5)
        self.send_command("M201", expected_response="Suction pump off")
        time.sleep(.7)
        self.send_command("M211", expected_response="Servo set to up position")
        time.sleep(.5)
        self.send_command("G91")
        self.send_command("G1 Y-2", expected_response="Motion Complete")
        self.send_command("G90")
        return
    
    def return_dealer(self):
        self.send_command("G1 Z1", expected_response="Motion Complete") 
        self.send_command("G100", expected_response="Probing Complete")
        self.send_command("M200", expected_response="Suction pump on")
        self.send_command("G1 Z0", expected_response="Motion Complete")
        self.send_command("G1 X12 Y2", expected_response="Motion Complete")
        self.send_command(f"G1 Z{self.drop_height}", expected_response="Motion Complete")
        self.send_command("M201", expected_response="Suction pump off")
        time.sleep(.7)
        self.send_command("G1 Z0", expected_response="Motion Complete")
        return
    
    def deal_dealer_down(self):
        self.send_command("G1 Z1", expected_response="Motion Complete") 
        self.send_command("G100", expected_response="Probing Complete") 
        self.send_command("M200", expected_response="Suction pump on")
        self.send_command("G91")
        self.send_command("G1 Z-0.4", expected_response="Motion Complete")
        self.send_command("G90")
        time.sleep(.5)
        self.send_command("G1 Z0", expected_response="Motion Complete")
        self.send_command("G1 X12 Y2", expected_response="Motion Complete") 
        self.send_command(f"G1 Z{self.drop_height}", expected_response="Motion Complete") 
        self.send_command("M201", expected_response="Suction pump off")
        time.sleep(.5)
        self.send_command("G1 Z0", expected_response="Motion Complete") 
        return ()
    
    def move_fliped(self, pos):
        x, y = pos
        self.send_command("G1 Z1", expected_response="Motion Complete") 
        self.send_command("G100", expected_response="Probing Complete") 
        self.send_command("M200", expected_response="Suction pump on")
        time.sleep(.5)
        self.send_command("G1 Z0", expected_response="Motion Complete")
        self.send_command(f"G1 X{x} Y{y}", expected_response="Motion Complete") 
        self.send_command(f"G1 Z{self.drop_height}", expected_response="Motion Complete") 
        self.send_command("M201", expected_response="Suction pump off")
        time.sleep(.5)
        self.send_command("G1 Z0", expected_response="Motion Complete") 
        return ()
    
    def deal_up_to(self, pos):
        x, y = pos
        self.send_command("G1 Z1", expected_response="Motion Complete") 
        self.send_command("G100", expected_response="Probing Complete") 
        self.send_command("M200", expected_response="Suction pump on")
        self.send_command("G91")
        self.send_command("G1 Z-0.4", expected_response="Motion Complete")
        self.send_command("G90")
        time.sleep(1)
        self.send_command("G1 Z0", expected_response="Motion Complete") 
        self.send_command(f"G1 X{x} Y{y}", expected_response="Motion Complete")
        self.send_command("M210", expected_response="Servo set to down position")
        time.sleep(0.5)
        self.send_command("M201", expected_response="Suction pump off")
        time.sleep(0.6)
        self.send_command("M211", expected_response="Servo set to up position")
        time.sleep(0.5)
        self.send_command("G91")
        self.send_command("G1 Y-2", expected_response="Motion Complete")
        self.send_command("G90")
        return ()
    
    def clean_cup(self):
        x, y = self.wipe_position
        self.send_command(f"G1 X{x} Y{y}", expected_response="Motion Complete")
        self.send_command("G1 Z.2", expected_response="Motion Complete")
        self.send_command("G100", expected_response="Probing Complete")
        self.send_command("G1 Z0", expected_response="Motion Complete")
        return ()
    
    def servo_up(self):
        return (self.send_command("M211", expected_response="Servo set to up position"))
               
    def servo_down(self):
        return (self.send_command("M210", expected_response="Servo set to down position"))
    
    def close(self):
        if self.ser and self.ser.is_open:
            self.ser.close()
            print("Serial connection closed")
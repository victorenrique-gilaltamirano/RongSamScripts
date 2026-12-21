import tkinter as tk
from tkinter import scrolledtext, messagebox
import serial
import re

# Configure serial port 
SERIAL_PORT = 'COM6' 
BAUD_RATE = 115200

class StepperControllerApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Stepper Motor Controller: sending pulses")
        self.root.geometry("400x350")
        self.root.configure(padx=10, pady=10)

        self.arduino = None

        # --- UI Elements ---
        self.status_label = tk.Label(root, text="Connecting to Arduino...", fg="orange", font=("Arial", 10, "bold"))
        self.status_label.pack(pady=(0, 10))

        input_frame = tk.Frame(root)
        input_frame.pack(fill=tk.X, pady=5)

        tk.Label(input_frame, text="Command (e.g., Z5):").pack(side=tk.LEFT)
        
        self.cmd_entry = tk.Entry(input_frame, width=15, font=("Arial", 12))
        self.cmd_entry.pack(side=tk.LEFT, padx=10)
        self.cmd_entry.bind('<Return>', self.send_command)

        self.send_btn = tk.Button(input_frame, text="Send", command=self.send_command, bg="#4CAF50", fg="white", width=8)
        self.send_btn.pack(side=tk.LEFT)

        tk.Label(root, text="System Log:").pack(anchor=tk.W, pady=(10, 0))
        self.log_area = scrolledtext.ScrolledText(root, height=10, state='disabled', font=("Consolas", 9))
        self.log_area.pack(fill=tk.BOTH, expand=True)

        # --- Initialization ---
        self.connect_serial()
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

    def log(self, message):
        self.log_area.config(state='normal')
        self.log_area.insert(tk.END, message + "\n")
        self.log_area.see(tk.END)
        self.log_area.config(state='disabled')

    def connect_serial(self):
        try:
            self.arduino = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=0)
            self.status_label.config(text=f"Ready on {SERIAL_PORT}", fg="green")
            self.log(f"Success: Connected to {SERIAL_PORT}")
            self.root.after(100, self.check_serial)
            
        except serial.SerialException as e:
            self.status_label.config(text="Hardware Disconnected", fg="red")
            self.log(f"Error: Could not open {SERIAL_PORT}.\nCheck connection and restart.")

    def send_command(self, event=None):
        # Prevent sending if already moving (button might be locked, but Enter key could trigger)
        if self.send_btn['state'] == 'disabled':
            return

        if not self.arduino or not self.arduino.is_open:
            messagebox.showerror("Error", "Arduino is not connected.")
            return

        command = self.cmd_entry.get().strip()
        if not command:
            return

        match = re.match(r'^([XYZxyz])([+-]?\d+)$', command)
        
        if not match:
            self.log("Invalid format. Use [Axis][Steps] (e.g., X10, Z-5)")
            return

        axis_letter = match.group(1).upper()
        value = int(match.group(2))

        axis_map = {'X': 0, 'Y': 1, 'Z': 2}
        axis_idx = axis_map[axis_letter]
        direction = 1 if value >= 0 else 0
        steps = abs(value)

        packet = f"{axis_idx},{direction},{steps}\n"
        try:
            self.arduino.write(packet.encode('utf-8'))
            self.log(f"Sent -> Axis: {axis_letter}, Dir: {direction}, Steps: {steps}")
            self.cmd_entry.delete(0, tk.END)
            
            # LOCK THE UI WHILE MOVING
            self.cmd_entry.config(state='disabled')
            self.send_btn.config(state='disabled', bg="grey")
            self.status_label.config(text="Status: MACHINE MOVING...", fg="blue")
            
        except Exception as e:
            self.log(f"Failed to send command: {e}")

    def check_serial(self):
        if self.arduino and self.arduino.is_open:
            try:
                while self.arduino.in_waiting:
                    raw_data = self.arduino.readline()
                    response = raw_data.decode('utf-8').strip()
                    if response:
                        self.log(f"Arduino <- {response}")
                        
                        # UNLOCK THE UI WHEN DONE OK K
                        if response == "K":
                            self.cmd_entry.config(state='normal')
                            self.send_btn.config(state='normal', bg="#4CAF50")
                            self.status_label.config(text=f"Ready on {SERIAL_PORT}", fg="green")
                            self.cmd_entry.focus() # Put cursor back in the box
                            
            except Exception as e:
                self.log(f"Serial read error: {e}")
                
        self.root.after(100, self.check_serial)

    def on_closing(self):
        if self.arduino and self.arduino.is_open:
            self.arduino.close()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = StepperControllerApp(root)
    app.cmd_entry.focus() 
    root.mainloop()

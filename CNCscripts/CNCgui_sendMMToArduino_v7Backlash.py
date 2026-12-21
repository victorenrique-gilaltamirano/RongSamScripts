import tkinter as tk
from tkinter import scrolledtext, messagebox
import serial
import time
import winsound

##### new additions:
# adding sending command F100 for feedrate 100mm/min, coding it as axis 8
# adding probe 1.5mm
# adding beep at program end
# adding command W13 o W-13 to turn on or off arduino pin 13, recommend 2..13, f.ex. coolnat spray in W13 W-13, coding it as axis 9
# adding keyboard jog wasdrf


# Configure serial port 
SERIAL_PORT = 'COM6' 
BAUD_RATE = 115200

#after testing with microscope camera and pulses, pulses per mm, as follows:
Xppmm = 133.35 #original 134
Yppmm = 133.35 #original 134
Zppmm = 144

#after experiment with microscope camera and pulses, backlash in each axis, as pulses:
Xbacklash = 37  ##units in pulses
Ybacklash = 45  ##units in pulses
Zbacklash = 72  ##units in pulses

class StepperControllerApp:
    def __init__(self, root):

        # --- Backlash Compensation Variables ---
        # referring to global variables
        self.backlash_steps = {'X': Xbacklash, 'Y': Ybacklash, 'Z': Zbacklash, 'F':0, 'W':0}
        # Start as None until the first move establishes a direction
        self.last_direction = {'X': None, 'Y': None, 'Z': None, 'F': None,'W': None}

        self.root = root
        self.root.title("Stepper Sequence Controller: sending MM to XYZ")
        self.root.geometry("1000x550")
        self.root.configure(padx=10, pady=10)

        self.arduino = None
        
        # --- Sequence State Variables ---
        self.command_queue = []
        self.is_running = False
        self.is_paused = False
        self.waiting_for_done = False

        # --- UI Elements --- Command Window
        rootComm = tk.Frame(root)
        rootComm.grid(column=0,row=5,sticky="n")


        self.status_label = tk.Label(rootComm, text="Connecting to Arduino...", fg="orange", font=("Arial", 10, "bold"))
        self.status_label.pack(pady=(0, 10))

        # Command Input Area
        tk.Label(rootComm, text="Command Sequence (One per line)\n(Relative coordinates X5)(Absolute aX0)(Feedrate F100)(Out W13 W-13):").pack(anchor=tk.W)
        self.cmd_text = scrolledtext.ScrolledText(rootComm, height=12, font=("Arial", 11),width=40)
        self.cmd_text.pack(expand=False, pady=(0, 10))
        
        # Pre-fill with a test sequence
        self.cmd_text.insert(tk.END, "F100\nZ1\nZ-1\nX-1\nX1\nY-1\nY1")

        # Control Buttons Frame
        btn_frame = tk.Frame(rootComm)
        btn_frame.pack(fill=tk.X, pady=5)

        self.run_btn = tk.Button(btn_frame, text="Run Sequence", command=self.start_sequence, bg="#4CAF50", fg="white", width=15)
        self.run_btn.pack(side=tk.LEFT, padx=(0, 5))

        self.pause_btn = tk.Button(btn_frame, text="Pause", command=self.toggle_pause, bg="#FF9800", fg="white", width=10, state='disabled')
        self.pause_btn.pack(side=tk.LEFT, padx=5)

        self.stop_btn = tk.Button(btn_frame, text="Stop", command=self.stop_sequence, bg="#F44336", fg="white", width=10, state='disabled')
        self.stop_btn.pack(side=tk.LEFT, padx=5)

        self.plot_btn = tk.Button(btn_frame, text="Clear Text", command=self.clear_text, width=10)
        self.plot_btn.pack(side=tk.LEFT, padx=5)

        # Log Area
        tk.Label(rootComm, text="System Log:").pack(anchor=tk.W, pady=(10, 0))
        self.log_area = scrolledtext.ScrolledText(rootComm, height=10, state='disabled', font=("Consolas", 9),width=60)
        self.log_area.pack(expand=False, pady=(0, 10))

        # --- UI Elements --- Jog Window
        rootJog = tk.Frame(root)
        rootJog.grid(column=1,row=5,sticky="n")

        self.Xpos_label = tk.Label(rootJog, text="X =", font=("Arial", 20, "bold"),background="red")
        self.Xpos_label.grid(column=0,row=5)

        self.Ypos_label = tk.Label(rootJog, text="Y =", font=("Arial", 20, "bold"),background="green")
        self.Ypos_label.grid(column=0,row=10)

        self.Zpos_label = tk.Label(rootJog, text="Z =", font=("Arial", 20, "bold"),background="blue")
        self.Zpos_label.grid(column=0,row=15)

        self.Xpos_txt = tk.Label(rootJog, text="0000.000", font=("Arial", 20, "bold"),background="light Salmon",width=8,cursor="hand2")
        self.Xpos_txt.grid(column=1,row=5,columnspan=3)
        self.Xpos_txt.bind("<Button-1>", self.copy_label_text)
        
        self.Ypos_txt = tk.Label(rootJog, text="0000.000", font=("Arial", 20, "bold"),background="light green",width=8,cursor="hand2")
        self.Ypos_txt.grid(column=1,row=10,columnspan=3)
        self.Ypos_txt.bind("<Button-1>", self.copy_label_text)
        
        self.Zpos_txt = tk.Label(rootJog, text="0000.000", font=("Arial", 20, "bold"),background="light sea green",width=8,cursor="hand2")
        self.Zpos_txt.grid(column=1,row=15,columnspan=3)
        self.Zpos_txt.bind("<Button-1>", self.copy_label_text)

        self.X_entry = tk.Entry(rootJog, width=10)
        self.X_entry.grid(column=4,row=5)

        self.Y_entry = tk.Entry(rootJog, width=10)
        self.Y_entry.grid(column=4,row=10)

        self.Z_entry = tk.Entry(rootJog, width=10)
        self.Z_entry.grid(column=4,row=15)

        tk.Button(rootJog,text="✈GoToX(abs)",command= lambda: self.jog_click("X"+str(float(self.X_entry.get())-float(self.Xpos_txt.cget("text"))))).grid(column=5,row=5)
        tk.Button(rootJog,text="✈GoToY(abs)",command= lambda: self.jog_click("Y"+str(float(self.Y_entry.get())-float(self.Ypos_txt.cget("text"))))).grid(column=5,row=10)
        tk.Button(rootJog,text="✈GoToZ(abs)",command= lambda: self.jog_click("Z"+str(float(self.Z_entry.get())-float(self.Zpos_txt.cget("text"))))).grid(column=5,row=15)

        tk.Button(rootJog,text="🞔GoToX/2",command= lambda: self.jog_click("X"+str(float(self.Xpos_txt.cget("text"))/2-float(self.Xpos_txt.cget("text"))))).grid(column=6,row=5)
        tk.Button(rootJog,text="🞔GoToY/2",command= lambda: self.jog_click("Y"+str(float(self.Ypos_txt.cget("text"))/2-float(self.Ypos_txt.cget("text"))))).grid(column=6,row=10)
        tk.Button(rootJog,text="⭳zProbe1.5",command= lambda: self.Zpos_txt.config(text="0001.500")).grid(column=6,row=15)   

        tk.Button(rootJog,text="🏠GoToX0",command= lambda: self.jog_click("X"+str(-float(self.Xpos_txt.cget("text"))))).grid(column=7,row=5)
        tk.Button(rootJog,text="🏠GoToY0",command= lambda: self.jog_click("Y"+str(-float(self.Ypos_txt.cget("text"))))).grid(column=7,row=10)
        tk.Button(rootJog,text="🏠GoToZ0",command= lambda: self.jog_click("Z"+str(-float(self.Zpos_txt.cget("text"))))).grid(column=7,row=15)

        tk.Button(rootJog,text="⚙️SetX0",command=lambda: self.Xpos_txt.config(text="0000.000")).grid(column=8,row=5)
        tk.Button(rootJog,text="⚙️SetY0",command=lambda: self.Ypos_txt.config(text="0000.000")).grid(column=8,row=10)
        tk.Button(rootJog,text="⚙️SetZ0",command=lambda: self.Zpos_txt.config(text="0000.000")).grid(column=8,row=15)

        tk.Button(rootJog,text="F=", command= lambda: self.jog_click("F"+str(int(self.feedRateEntry.get())))).grid(column=3,row=20,sticky="e")
        self.feedRateEntry = tk.Entry(rootJog,text="",width=10)
        self.feedRateEntry.grid(column=4,row=20)
        tk.Label(rootJog,text="mm/min").grid(column=5,row=20)

        rootTable = tk.Frame(rootJog,borderwidth=2,relief="solid")
        rootTable.grid(column=0,row=25,sticky="w",columnspan=8,rowspan=7)


        tk.Button(rootTable,text="F30",command=lambda: self.jog_click("F30"),background="ivory").grid(column=5,row=25)
        tk.Button(rootTable,text="F85",command=lambda: self.jog_click("F85"),background="ivory").grid(column=6,row=25)       
        tk.Button(rootTable,text="F110",command=lambda: self.jog_click("F110"),background="ivory").grid(column=7,row=25)
        
        tk.Button(rootTable,text="X-10",command=lambda: self.jog_click("X-10"),background="light pink").grid(column=0,row=45)
        tk.Button(rootTable,text="X-1",command=lambda: self.jog_click("X-1"),background="light pink").grid(column=1,row=45)       
        tk.Button(rootTable,text="X-0.1",command=lambda: self.jog_click("X-0.1"),background="light pink").grid(column=2,row=45)       
        tk.Button(rootTable,text="X-0.01",command=lambda: self.jog_click("X-0.01"),background="light pink").grid(column=3,row=45)
        tk.Button(rootTable,text="X0.01",command=lambda: self.jog_click("X0.01"),background="salmon").grid(column=5,row=45)
        tk.Button(rootTable,text="X0.1",command=lambda: self.jog_click("X0.1"),background="salmon").grid(column=6,row=45)        
        tk.Button(rootTable,text="X1",command=lambda: self.jog_click("X1"),background="salmon").grid(column=7,row=45)       
        tk.Button(rootTable,text="X10",command=lambda: self.jog_click("X10"),background="salmon").grid(column=8,row=45)

        

        tk.Button(rootTable,text="Y10",command=lambda: self.jog_click("Y10"),background="seagreen3").grid(column=4,row=25)
        tk.Button(rootTable,text="Y1",command=lambda: self.jog_click("Y1"),background="seagreen3").grid(column=4,row=30)      
        tk.Button(rootTable,text="Y0.1",command=lambda: self.jog_click("Y0.1"),background="seagreen3").grid(column=4,row=35)       
        tk.Button(rootTable,text="Y0.01",command=lambda: self.jog_click("Y0.01"),background="seagreen3").grid(column=4,row=40)
        tk.Button(rootTable,text="Y-0.01",command=lambda: self.jog_click("Y-0.01"),background="pale green").grid(column=4,row=50)
        tk.Button(rootTable,text="Y-0.1",command=lambda: self.jog_click("Y-0.1"),background="pale green").grid(column=4,row=55)      
        tk.Button(rootTable,text="Y-1",command=lambda: self.jog_click("Y-1"),background="pale green").grid(column=4,row=60)   
        tk.Button(rootTable,text="Y-10",command=lambda: self.jog_click("Y-10"),background="pale green").grid(column=4,row=65)

        tk.Button(rootTable,text="Z10",command=lambda: self.jog_click("Z10"),background="royalblue2").grid(column=9,row=25)
        tk.Button(rootTable,text="Z1",command=lambda: self.jog_click("Z1"),background="royalblue2").grid(column=9,row=30)       
        tk.Button(rootTable,text="Z0.1",command=lambda: self.jog_click("Z0.1"),background="royalblue2").grid(column=9,row=35)      
        tk.Button(rootTable,text="Z0.01",command=lambda: self.jog_click("Z0.01"),background="royalblue2").grid(column=9,row=40)
        tk.Button(rootTable,text="Z-0.01",command=lambda: self.jog_click("Z-0.01"),background="skyblue2").grid(column=9,row=50)
        tk.Button(rootTable,text="Z-0.1",command=lambda: self.jog_click("Z-0.1"),background="skyblue2").grid(column=9,row=55)       
        tk.Button(rootTable,text="Z-1",command=lambda: self.jog_click("Z-1"),background="skyblue2").grid(column=9,row=60)
        tk.Button(rootTable,text="Z-10",command=lambda: self.jog_click("Z-10"),background="skyblue2").grid(column=9,row=65)


        tk.Label(rootJog,text="W13:").grid(column=0,row=50)
        tk.Button(rootJog,text="Spray ON",command=lambda: self.jog_click("W13")).grid(column=1,row=50)
        tk.Button(rootJog,text="Spray OFF",command=lambda: self.jog_click("W-13")).grid(column=2,row=50)
        
        



        

        # --- Initialization ---
        self.connect_serial()
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)






        ############### START keyboard Jog
        ####### init area
        tk.Label(rootJog,text="KeyJog:").grid(column=0,row=45)
        self.toggle_button = tk.Button(
            rootJog, 
            text="DISABLED", 
            command=self.toggle_printing,
            bg="#f8d7da", 
            fg="#721c24"
        )
        self.toggle_button.grid(column=1,row=45)


        # Text Entry Widget
        self.entry_field = tk.Entry(rootJog, width=4)
        self.entry_field.grid(column=2,row=45)
        self.entry_field.insert(0, 'wasdrfWASDRF')
        self.entry_field.focus_set()

        # Bind keypress events on the entry widget
        self.entry_field.bind("<KeyPress>", self.on_key_press)
        # Target keys to filter for
        self.target_keys = set("wasdrfeqWASDRFEQ")
        
        # State flag for printing
        self.is_enabled = False

    ## methods area
        
    def toggle_printing(self):
        self.entry_field.delete(0,"end")
        self.is_enabled = not self.is_enabled
        if self.is_enabled:
            self.toggle_button.config(
                text="ENABLED", 
                bg="#d4edda", 
                fg="#155724"
            )
            self.entry_field.focus_set()
        else:
            self.toggle_button.config(
                text="DISABLED", 
                bg="#f8d7da", 
                fg="#721c24"
            )

    def on_key_press(self, event):
        self.entry_field.delete(0,"end")
        # Check if printing is enabled and the key matches target keys
        if self.is_enabled and event.char in self.target_keys:
            match event.char:
                case 'w':
                    self.jog_click("Y1")
                case 'a':
                    self.jog_click("X-1")
                case 's':
                    self.jog_click("Y-1")
                case 'd':
                    self.jog_click("X1")
                case 'r':
                    self.jog_click("Z1")
                case 'f':
                    self.jog_click("Z-1")
                case 'W':
                    self.jog_click("Y0.1")
                case 'A':
                    self.jog_click("X-0.1")
                case 'S':
                    self.jog_click("Y-0.1")
                case 'D':
                    self.jog_click("X0.1")
                case 'R':
                    self.jog_click("Z0.1")
                case 'F':
                    self.jog_click("Z-0.1")
                case 'e':
                    if self.feedRateEntry.get() == "":
                        self.jog_click("F10")
                    self.jog_click("F"+str(int(self.feedRateEntry.get())+10))
                case 'q':
                    if self.feedRateEntry.get() == "":
                        self.jog_click("F00")
                    self.jog_click("F"+str(int(self.feedRateEntry.get())-10))              
                case 'E':
                    if self.feedRateEntry.get() == "":
                        self.jog_click("F10")
                    self.jog_click("F"+str(int(self.feedRateEntry.get())+1))
                case 'Q':
                    if self.feedRateEntry.get() == "":
                        self.jog_click("F00")
                    self.jog_click("F"+str(int(self.feedRateEntry.get())-1))
    ######## END keyboard jog
            

    def copy_label_text(self,event):
        # Get the widget that triggered the click event
        label_widget = event.widget
        # Extract the text value from that label
        text_to_copy = label_widget.cget("text")
        
        # Clear the clipboard and add the text
        root.clipboard_clear()
        root.clipboard_append(text_to_copy)
        
        # Optional visual indicator
        print(f"Copied to clipboard: {text_to_copy}")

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

    # --- Sequence Control Logic ---
    
    def start_sequence(self):
        if not self.arduino or not self.arduino.is_open:
            messagebox.showerror("Error", "Arduino is not connected.")
            return

        # Read all text, split by lines, remove empty lines and whitespace
        raw_text = self.cmd_text.get("1.0", tk.END)
        commands = [cmd.strip() for cmd in raw_text.split('\n') if cmd.strip()]
        
        if not commands:
            self.log("Error: Sequence is empty.")
            return

        self.command_queue = commands
        self.total_queue = len(self.command_queue)
        self.is_running = True
        self.is_paused = False
        self.waiting_for_done = False
        
        # Update UI
        self.run_btn.config(state='disabled', bg="grey")
        self.cmd_text.config(state='disabled')
        self.pause_btn.config(state='normal', text="Pause", bg="#FF9800")
        self.stop_btn.config(state='normal')
        self.status_label.config(text="Status: SEQUENCE RUNNING...", fg="blue")
        
        self.log(f"--- Starting sequence ({len(self.command_queue)} commands) ---")
        self.command_counter = 0
        self.startTime = time.perf_counter()
        self.process_next_command()

    def process_next_command(self):
        if not self.is_running or self.is_paused or self.waiting_for_done:
            return

        # If queue is empty, we are done
        if not self.command_queue:
            self.finish_sequence("Sequence completed successfully.")
            return

        # Pop the next command from the top of the queue
        command = self.command_queue.pop(0)
        #match = re.match(r'^([XYZxyz])([+-]?\d+)$', command)

        ################# add abslute coordinates and comments
        #add if command[0]=="a": command = entry - label
        if command[0].lower() == "a":
            if command[1].upper() == "X":
                command = "X"+str(float(command[2:])-float(self.Xpos_txt.cget("text")))
            if command[1].upper() == "Y":
                            command = "Y"+str(float(command[2:])-float(self.Ypos_txt.cget("text")))
            if command[1].upper() == "Z":
                            command = "Z"+str(float(command[2:])-float(self.Zpos_txt.cget("text")))


        if command[0].upper() not in ["X","Y","Z","F","W"]:
            command = "X0" #no operaton, consider just as comment, skip line

        ################# end of absolute coordinates and comments


        match = command
                    
        if not match:
            self.log("Invalid format. Use [Axis][mm] (e.g., X10, Z-5)")
            return
            
        axis_letter = match[0].upper()
        value = float(match[1:])
            
        axis_map = {'X': 0, 'Y': 1, 'Z': 2,'F': 8,'W': 9}
        axis_idx = axis_map[axis_letter]
        direction = 1 if value >= 0 else 0
        if axis_idx == 0:
            steps = int(abs(value*Xppmm))
            display = round(float(self.Xpos_txt.cget("text"))+value,3)
            self.Xpos_txt.config(text=f"{display:08.3f}")
        if axis_idx == 1:
            steps = int(abs(value*Yppmm))
            display = round(float(self.Ypos_txt.cget("text"))+value,3)
            self.Ypos_txt.config(text=f"{display:08.3f}")
        if axis_idx == 2:
            steps = int(abs(value*Zppmm))
            display = round(float(self.Zpos_txt.cget("text"))+value,3)
            self.Zpos_txt.config(text=f"{display:08.3f}")

        #send feedrate
        if axis_idx == 8:
             if value>110:
                  value = 110
             steps = abs(int(value))
             self.feedRateEntry.delete(0,"end")
             self.feedRateEntry.insert(0,str(steps))
        
        #send output pin
        if axis_idx == 9:
            steps = abs(int(value)) # pin value, preferably 2..13
             

        # --- START BACKLASH COMPENSATION SNIPPET ---
        # If the axis has moved before, check if it is changing direction
        if self.last_direction[axis_letter] is not None:
            if self.last_direction[axis_letter] != direction:
                
                # Add the backlash pulses to take up the mechanical slack
                steps += self.backlash_steps[axis_letter]
                
                self.log(f"Backlash compensated: Added {self.backlash_steps[axis_letter]} steps to {axis_letter} axis.")

        # Save this direction for the next command's comparison
        self.last_direction[axis_letter] = direction
        # --- END BACKLASH COMPENSATION SNIPPET ---

        packet = f"{axis_idx},{direction},{steps}\n"
        try:
            self.arduino.write(packet.encode('utf-8'))
            self.command_counter = self.command_counter + 1
            self.log(f"{self.command_counter}/{self.total_queue} Executing: {command} -> (Axis: {axis_letter}, Dir: {direction}, Steps: {steps})")
            self.waiting_for_done = True
        except Exception as e:
            self.log(f"Failed to send command: {e}")
            self.finish_sequence("Sequence aborted due to serial error.")

    def jog_click(self,distance):
                
            if not self.arduino or not self.arduino.is_open:
                messagebox.showerror("Error", "Arduino is not connected.")
                return


            if self.waiting_for_done==False:
    
                command = distance
                if not command:
                    return
        
                #match = re.match(r'^([XYZxyz])([+-]?\d+)$', command)
                match = command
                
                if not match:
                    self.log("Invalid format. Use [Axis][mm] (e.g., X10, Z-5)")
                    return
        
                axis_letter = match[0].upper()
                value = float(match[1:])
        
                axis_map = {'X': 0, 'Y': 1, 'Z': 2,'F': 8,'W': 9}
                axis_idx = axis_map[axis_letter]
                direction = 1 if value >= 0 else 0
                if axis_idx == 0:
                    steps = int(abs(value*Xppmm))
                    display = round(float(self.Xpos_txt.cget("text"))+value,3)
                    self.Xpos_txt.config(text=f"{display:08.3f}")
                if axis_idx == 1:
                    steps = int(abs(value*Yppmm))
                    display = round(float(self.Ypos_txt.cget("text"))+value,3)
                    self.Ypos_txt.config(text=f"{display:08.3f}")
                if axis_idx == 2:
                    steps = int(abs(value*Zppmm))
                    display = round(float(self.Zpos_txt.cget("text"))+value,3)
                    self.Zpos_txt.config(text=f"{display:08.3f}")

                #send feedrate
                if axis_idx == 8:
                    if value>110:
                        value = 110
                    steps = abs(int(value))
                    self.feedRateEntry.delete(0,"end")
                    self.feedRateEntry.insert(0,str(steps))

                if axis_idx == 9:
                    steps = int(abs(value))

                # --- START BACKLASH COMPENSATION SNIPPET ---
                # If the axis has moved before, check if it is changing direction
                if self.last_direction[axis_letter] is not None:
                    if self.last_direction[axis_letter] != direction:
                                
                        # Add the backlash pulses to take up the mechanical slack
                        steps += self.backlash_steps[axis_letter]
                                
                        self.log(f"Backlash compensated: Added {self.backlash_steps[axis_letter]} steps to {axis_letter} axis.")
                
                # Save this direction for the next command's comparison
                self.last_direction[axis_letter] = direction
                # --- END BACKLASH COMPENSATION SNIPPET ---
        
                packet = f"{axis_idx},{direction},{steps}\n"
                try:
                    self.arduino.write(packet.encode('utf-8'))
                    self.log(f"Executing: {command} -> (Axis: {axis_letter}, Dir: {direction}, Steps: {steps})")
                    self.waiting_for_done = True
                except Exception as e:
                    self.log(f"Failed to send command: {e}")
                    self.finish_sequence("Sequence aborted due to serial error.")
                              
            else:
                self.log("Machine is Running... wait for K")
                
      

    def toggle_pause(self):
        if not self.is_running: return
        
        self.is_paused = not self.is_paused
        
        if self.is_paused:
            self.pause_btn.config(text="Resume", bg="#4CAF50")
            self.status_label.config(text="Status: PAUSED", fg="orange")
            self.log("--- Sequence paused ---")
        else:
            self.pause_btn.config(text="Pause", bg="#FF9800")
            self.status_label.config(text="Status: SEQUENCE RUNNING...", fg="blue")
            self.log("--- Sequence resumed ---")
            self.process_next_command()

    def stop_sequence(self):
        self.is_running = False
        self.command_queue.clear()
        self.finish_sequence("Sequence stopped by user. (Note: Arduino will finish its current active move).")

    def finish_sequence(self, message):
        self.is_running = False
        self.is_paused = False
        self.waiting_for_done = False
        self.command_queue = []
        self.endTime = time.perf_counter()
        elapsed = self.endTime - self.startTime
        timeElapsedFormat = time.strftime("%Hh%Mm%Ss", time.gmtime(elapsed))
        self.log(f"--- {message} --- in {timeElapsedFormat}")
        winsound.Beep(550, 1000)
        
        # Unlock UI
        self.run_btn.config(state='normal', bg="#4CAF50")
        self.cmd_text.config(state='normal')
        self.pause_btn.config(state='disabled', bg="#FF9800")
        self.stop_btn.config(state='disabled')
        self.status_label.config(text=f"Ready on {SERIAL_PORT}", fg="green")

    # --- Background Polling ---
    
    def check_serial(self):
        if self.arduino and self.arduino.is_open:
            try:
                while self.arduino.in_waiting:
                    raw_data = self.arduino.readline()
                    response = raw_data.decode('utf-8').strip()
                    if response:
                        self.log(f"Arduino <- {response}")
                        
                        if response == "K":
                            self.waiting_for_done = False
                            # If running, fire the next command immediately
                            if self.is_running:
                                self.process_next_command()
                            
            except Exception as e:
                self.log(f"Serial read error: {e}")
                
        self.root.after(100, self.check_serial)

    def on_closing(self):
        if self.arduino and self.arduino.is_open:
            self.arduino.close()
        self.root.destroy()

    def clear_text(self):
        self.cmd_text.delete("1.0", "end")
        

if __name__ == "__main__":
    
    root = tk.Tk()
    app = StepperControllerApp(root)
    root.mainloop()

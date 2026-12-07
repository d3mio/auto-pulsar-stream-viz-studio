import time
import random
import threading
import queue
import tkinter as tk
import customtkinter as ctk
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import numpy as np

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

class CircularGauge(ctk.CTkCanvas):
    def __init__(self, master, width=160, height=160, title="Gauge", unit=""):
        super().__init__(master, width=width, height=height, bg="#242424", highlightthickness=0)
        self.width = width
        self.height = height
        self.title = title
        self.unit = unit
        self.value = 0.0
        self.max_val = 100.0
        self.draw_gauge()

    def set_value(self, val):
        self.value = max(0.0, min(val, self.max_val))
        self.draw_gauge()

    def draw_gauge(self):
        self.delete("all")
        cx, cy, r = self.width / 2, self.height / 2 + 10, 55
        self.create_arc(cx - r, cy - r, cx + r, cy + r, start=200, extent=-320, outline="#333333", width=10, style="arc")
        extent = -320 * (self.value / self.max_val)
        color = "#2ecc71" if self.value < 75 else ("#f1c40f" if self.value < 90 else "#e74c3c")
        self.create_arc(cx - r, cy - r, cx + r, cy + r, start=200, extent=extent, outline=color, width=10, style="arc")
        self.create_text(cx, cy - 15, text=self.title, fill="#aaaaaa", font=("Segoe UI", 11, "bold"))
        self.create_text(cx, cy + 10, text=f"{self.value:.1f}", fill="#ffffff", font=("Segoe UI", 16, "bold"))
        self.create_text(cx, cy + 30, text=self.unit, fill="#888888", font=("Segoe UI", 9))

class PulsarStreamApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PulsarStream: Real-Time Data Visualizer Studio")
        self.geometry("1280x800")
        self.minsize(1024, 720)

        self.is_running = True
        self.paused = False
        self.data_queue = queue.Queue()
        self.max_points = 50
        self.time_data = list(range(-self.max_points, 0))
        self.stream_data = [0.0] * self.max_points
        self.threshold = 75.0
        self.anomaly_count = 0
        self.packet_count = 0

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.setup_sidebar()
        self.setup_main_content()

        self.worker_thread = threading.Thread(target=self.data_producer, daemon=True)
        self.worker_thread.start()

        self.after(100, self.update_gui_loop)

    def setup_sidebar(self):
        self.sidebar = ctk.CTkFrame(self, width=280, corner_radius=0, fg_color=("#1a1a1a", "#121212"))
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_rowconfigure(7, weight=1)

        self.logo_label = ctk.CTkLabel(self.sidebar, text="⚡ PulsarStream", font=("Segoe UI", 22, "bold"), text_color="#3498db")
        self.logo_label.grid(row=0, column=0, padx=20, pady=(25, 15), sticky="w")

        self.sub_label = ctk.CTkLabel(self.sidebar, text="TELEMETRY STUDIO v2.4", font=("Segoe UI", 10, "bold"), text_color="#666666")
        self.sub_label.grid(row=1, column=0, padx=20, pady=(0, 20), sticky="w")

        self.ctrl_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.ctrl_frame.grid(row=2, column=0, padx=20, pady=10, sticky="ew")
        self.ctrl_frame.grid_columnconfigure((0, 1), weight=1)

        self.btn_toggle = ctk.CTkButton(self.ctrl_frame, text="Pause", fg_color="#e67e22", hover_color="#d35400", command=self.toggle_stream)
        self.btn_toggle.grid(row=0, column=0, padx=(0, 5), sticky="ew")

        self.btn_reset = ctk.CTkButton(self.ctrl_frame, text="Reset", fg_color="#7f8c8d", hover_color="#95a5a6", command=self.reset_data)
        self.btn_reset.grid(row=0, column=1, padx=(5, 0), sticky="ew")

        self.thresh_label = ctk.CTkLabel(self.sidebar, text="Alert Threshold: 75.0", font=("Segoe UI", 12))
        self.thresh_label.grid(row=3, column=0, padx=20, pady=(20, 5), sticky="w")

        self.thresh_slider = ctk.CTkSlider(self.sidebar, from_=10.0, to=100.0, number_of_steps=90, command=self.update_threshold)
        self.thresh_slider.set(75.0)
        self.thresh_slider.grid(row=4, column=0, padx=20, pady=(0, 15), sticky="ew")

        self.freq_label = ctk.CTkLabel(self.sidebar, text="Sampling Rate: 50 Hz", font=("Segoe UI", 12))
        self.freq_label.grid(row=5, column=0, padx=20, pady=(10, 5), sticky="w")

        self.freq_slider = ctk.CTkSlider(self.sidebar, from_=1, to=100, number_of_steps=99)
        self.freq_slider.set(50)
        self.freq_slider.grid(row=6, column=0, padx=20, pady=(0, 20), sticky="ew")

        self.status_box = ctk.CTkTextbox(self.sidebar, width=240, height=180, fg_color="#0a0a0a", text_color="#00ff66", font=("Consolas", 11))
        self.status_box.grid(row=7, column=0, padx=20, pady=(10, 20), sticky="nsew")
        self.status_box.insert("0.0", "[SYSTEM] Initialized successfully.\n[SYSTEM] Pipeline active.\n")
        self.status_box.configure(state="disabled")

    def setup_main_content(self):
        self.main_view = ctk.CTkFrame(self, fg_color=("#1f1f1f", "#181818"), corner_radius=0)
        self.main_view.grid(row=0, column=1, sticky="nsew")
        self.main_view.grid_rowconfigure(1, weight=1)
        self.main_view.grid_columnconfigure(0, weight=1)

        self.top_bar = ctk.CTkFrame(self.main_view, fg_color="transparent", height=100)
        self.top_bar.grid(row=0, column=0, padx=25, pady=20, sticky="ew")
        self.top_bar.grid_columnconfigure((0, 1, 2, 3), weight=1)

        self.gauge_load = CircularGauge(self.top_bar, title="SYS LOAD", unit="%")
        self.gauge_load.grid(row=0, column=0, padx=10, sticky="nsew")

        self.gauge_temp = CircularGauge(self.top_bar, title="CORE TEMP", unit="°C")
        self.gauge_temp.grid(row=0, column=1, padx=10, sticky="nsew")

        self.gauge_flow = CircularGauge(self.top_bar, title="FLOW RATE", unit="MB/s")
        self.gauge_flow.grid(row=0, column=2, padx=10, sticky="nsew")

        self.metrics_frame = ctk.CTkFrame(self.top_bar, fg_color="#242424", corner_radius=8)
        self.metrics_frame.grid(row=0, column=3, padx=10, sticky="nsew")
        self.metrics_frame.grid_rowconfigure((0, 1), weight=1)
        self.metrics_frame.grid_columnconfigure(0, weight=1)

        self.lbl_pkts = ctk.CTkLabel(self.metrics_frame, text="PACKETS: 0", font=("Segoe UI", 13, "bold"), text_color="#3498db")
        self.lbl_pkts.grid(row=0, column=0, padx=15, pady=(15, 5), sticky="w")

        self.lbl_anoms = ctk.CTkLabel(self.metrics_frame, text="ANOMALIES: 0", font=("Segoe UI", 13, "bold"), text_color="#e74c3c")
        self.lbl_anoms.grid(row=1, column=0, padx=15, pady=(5, 15), sticky="w")

        self.chart_frame = ctk.CTkFrame(self.main_view, fg_color="#242424", corner_radius=12)
        self.chart_frame.grid(row=1, column=0, padx=25, pady=(0, 25), sticky="nsew")
        self.chart_frame.grid_rowconfigure(0, weight=1)
        self.chart_frame.grid_columnconfigure(0, weight=1)

        plt.style.use("dark_background")
        self.fig, self.ax = plt.subplots(figsize=(8, 4), dpi=100)
        self.fig.patch.set_facecolor("#242424")
        self.ax.set_facecolor("#1a1a1a")

        self.line, = self.ax.plot(self.time_data, self.stream_data, color="#00ffcc", linewidth=2, label="Live Stream")
        self.thresh_line = self.ax.axhline(y=self.threshold, color="#e74c3c", linestyle="--", linewidth=1.5, label="Threshold")

        self.ax.set_title("High-Frequency Sensor Telemetry Stream", fontsize=12, color="#ffffff", pad=10)
        self.ax.set_xlabel("Time Window (frames)", fontsize=10, color="#aaaaaa")
        self.ax.set_ylabel("Signal Amplitude", fontsize=10, color="#aaaaaa")
        self.ax.tick_params(colors="#888888", labelsize=9)
        self.ax.grid(True, linestyle=":", alpha=0.3, color="#555555")
        self.ax.legend(loc="upper left", facecolor="#1a1a1a", edgecolor="none", labelcolor="#ffffff")
        self.fig.tight_layout()

        self.canvas = FigureCanvasTkAgg(self.fig, master=self.chart_frame)
        self.canvas.draw()
        self.canvas.get_tk_widget().grid(row=0, column=0, sticky="nsew", padx=10, pady=10)

    def data_producer(self):
        base_val = 50.0
        while self.is_running:
            if not self.paused:
                noise = random.gauss(0, 5)
                sine_wave = 15 * np.sin(time.time() * 3)
                spike = 30 if random.random() < 0.05 else 0
                val = max(5.0, min(98.0, base_val + noise + sine_wave + spike))
                self.data_queue.put(val)
            time.sleep(0.05)

    def update_gui_loop(self):
        if not self.is_running:
            return

        updated = False
        while not self.data_queue.empty():
            val = self.data_queue.get()
            self.packet_count += 1
            self.stream_data.pop(0)
            self.stream_data.append(val)

            self.gauge_load.set_value(val)
            self.gauge_temp.set_value(val * 0.85 + random.uniform(-2, 2))
            self.gauge_flow.set_value(val * 0.4 + random.uniform(-1, 1))

            if val > self.threshold:
                self.anomaly_count += 1
                self.log_message(f"[WARNING] Threshold breached! Value: {val:.2f}")

            updated = True

        if updated:
            self.line.set_ydata(self.stream_data)
            self.ax.relim()
            self.ax.autoscale_view(scalex=False, scaley=True)
            self.canvas.draw()

            self.lbl_pkts.configure(text=f"PACKETS: {self.packet_count}")
            self.lbl_anoms.configure(text=f"ANOMALIES: {self.anomaly_count}")

        self.after(40, self.update_gui_loop)

    def toggle_stream(self):
        self.paused = not self.paused
        if self.paused:
            self.btn_toggle.configure(text="Resume", fg_color="#27ae60", hover_color="#2ecc71")
            self.log_message("[SYSTEM] Stream paused.")
        else:
            self.btn_toggle.configure(text="Pause", fg_color="#e67e22", hover_color="#d35400")
            self.log_message("[SYSTEM] Stream resumed.")

    def reset_data(self):
        self.stream_data = [0.0] * self.max_points
        self.packet_count = 0
        self.anomaly_count = 0
        self.log_message("[SYSTEM] Buffers cleared.")

    def update_threshold(self, val):
        self.threshold = float(val)
        self.thresh_label.configure(text=f"Alert Threshold: {self.threshold:.1f}")
        self.thresh_line.set_ydata([self.threshold, self.threshold])
        self.canvas.draw()

    def log_message(self, msg):
        self.status_box.configure(state="normal")
        self.status_box.insert("end", msg + "\n")
        self.status_box.see("end")
        self.status_box.configure(state="disabled")

    def destroy(self):
        self.is_running = False
        super().destroy()

if __name__ == "__main__()":
    app = PulsarStreamApp()
    app.mainloop()

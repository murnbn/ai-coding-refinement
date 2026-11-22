import threading
import time

def worker():
    time.sleep(60)

thread = threading.Thread(target=worker)
thread.start()

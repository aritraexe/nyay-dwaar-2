import os

bind = "0.0.0.0:" + os.getenv("PORT", "3000")
workers = int(os.getenv("WEB_CONCURRENCY", "2"))
worker_class = "gthread"
threads = 3
timeout = 45
accesslog = None
errorlog = "-"
forwarded_allow_ips = ""
limit_request_line = 4094

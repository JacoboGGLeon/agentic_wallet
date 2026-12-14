"""Legacy UI drivers run in isolated processes via test_integration.py.

They modify boto3 and start servers at import time; never import them during
normal pytest collection. Integration tests explicitly execute both drivers.
"""
collect_ignore = ['test_dashboard.py', 'test_proxy_browser.py']

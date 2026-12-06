@echo off
:: Right-click -> Run as administrator
:: Fixes the most common "same WiFi but phone cannot reach PC" issues on Windows.

echo Setting Wi-Fi network to Private (allows LAN access)...
powershell -NoProfile -Command "Set-NetConnectionProfile -InterfaceAlias 'Wi-Fi' -NetworkCategory Private"

echo Adding firewall rule for TCP port 8000...
netsh advfirewall firewall delete rule name="Jodiva Call API 8000" >nul 2>&1
netsh advfirewall firewall add rule name="Jodiva Call API 8000" dir=in action=allow protocol=TCP localport=8000

echo.
echo Done. On your phone browser open:
echo   http://192.168.1.78:8000/health
echo.
echo PC must be on Wi-Fi 192.168.1.78 and start_server.bat must be running.
echo Phone IP should also start with 192.168.1  (Settings - Wi-Fi - details).
echo.
pause
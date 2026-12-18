@echo off
:: Run as Administrator (right-click -> Run as administrator)
netsh advfirewall firewall add rule name="Jodiva Call API 8000" dir=in action=allow protocol=TCP localport=8000
netsh advfirewall firewall add rule name="Jodiva Call API 8000 OUT" dir=out action=allow protocol=TCP localport=8000
echo.
echo If you see "Ok.", port 8000 is allowed. Test on phone:
echo   http://192.168.1.78:8000/health
echo.
pause
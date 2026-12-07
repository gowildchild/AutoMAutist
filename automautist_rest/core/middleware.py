#################### ########### ######## ####### ####### ###### ## * ..
####### AutoMAutist - Digital Autism Assistant, Coach and Caretaker       d..
######       .                                                        *  d8..
##### e            d8 *            e    e  .   e        +   8   ,e  d8   d8 *
#### d8b   88__88_d88__ e88~-_    d8b  d8b    d8b__ 88 ____d8____"_d88 __d8__
### /Y88b  88  88 888  d888   i  d888bdY88b  /Y8b   88  88 88   88 C8    88 .
## /  Y88b 88  88 888  8888   | / Y88Y Y888b/  Y8b  88  88 88   88 Y8b   88 *
# /____Y88b88  88 888  Y888   '/   YY   Y8b/____Y8b 88  88 88   88  88D  88 .
#/      Y88"8_-88 "88_/ "88_-~/      *   Y/8b    \Yb"8_-88 "8_/ 8\_8P   "8_/
#        \        +          /           /.......
#
#        +                       https://github.com/gowildchild/AutoMAutist
#               Copyright (c)2009-2026 by Gunther Voet, All Rights Reserved
############################################################## #  #   #  *  .
# Released under strict Non-Commercial Open-Source License Terms.
import json
import time
from core.models import ApiAuditLog


class ApiRequestAuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith("/api/"):
            return self.get_response(request)

        t0 = time.monotonic()
        response = self.get_response(request)
        duration_ms = int((time.monotonic() - t0) * 1000)

        err_msg = ""
        if response.status_code >= 400:
            try:
                data = json.loads(response.content.decode("utf-8", errors="replace"))
                err_msg = str(data.get("error") or data)[:500]
            except Exception:
                err_msg = response.content.decode("utf-8", errors="replace")[:500]

        client_ip = request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR", "")).split(",")[0].strip()
        ApiAuditLog.objects.create(
            method=request.method,
            path=request.path[:255],
            client_ip=client_ip[:64],
            status_code=response.status_code,
            duration_ms=duration_ms,
            error_detail=err_msg,
        )
        # Keep table compact (last 500 entries)
        stale_ids = ApiAuditLog.objects.values_list("id", flat=True)[500:]
        if stale_ids:
            ApiAuditLog.objects.filter(id__in=list(stale_ids)).delete()

        return response

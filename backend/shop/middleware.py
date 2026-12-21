"""Extra security headers Django doesn't send by itself."""

# The API never needs the camera, microphone, location or payment APIs.
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"


class PermissionsPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        return response


class RejectNullBytesMiddleware:
    """Answer 400 when the address or query holds a NUL character.

    PostgreSQL cannot store or compare text containing NUL, so a filter like
    ?category=%00 would otherwise end in a 500 error. Request bodies are
    already covered: DRF's text fields refuse NUL characters.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if "\x00" in request.path or any("\x00" in k or any("\x00" in v for v in vs)
                                         for k, vs in request.GET.lists()):
            from django.http import JsonResponse
            return JsonResponse({"detail": "Invalid characters in the request.", "code": "bad_characters"}, status=400)
        return self.get_response(request)

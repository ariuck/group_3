from rest_framework.decorators import api_view
from rest_framework.response import Response


@api_view(["GET"])
def index(request):
    return Response({"app": "ai_gateway", "message": "Hello, world. You're at the ai-gateway index."})

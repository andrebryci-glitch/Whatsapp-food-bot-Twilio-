from django.http import HttpResponse

def home(request):
    return HttpResponse("Food Bot API is working!")
from django.urls import path
from .views import *
urlpatterns = [
    path("create/", CreatePresentation.as_view()),     
    path("list/", ListPresentations.as_view()),           
    path("<str:code>/get/", GetPresentation.as_view()),  
    
    path("<str:code>/save/", SavePresentation.as_view()), 
    path("<str:code>/slide/", ChangeSlide.as_view()),     
    
    path("<str:code>/attach/", AttachPresentationToSession.as_view()),
    path("<str:code>/unattach/", UnattachPresentationFromSession.as_view()),
    path("<str:code>/delete/", DeletePresentation.as_view()),
    path("<str:code>/duplicate/", DuplicatePresentation.as_view()),
    path("<str:code>/share/", SharePresentation.as_view())
]
    
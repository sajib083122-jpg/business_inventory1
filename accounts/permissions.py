from rest_framework import permissions


class IsAdmin(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == 'admin'



class IsAdminOrManager(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and (request.user.role == 'admin' or request.user.role == 'manager')    



# class isAdminOrManagerOrStaff(permissions.BasePermission):
#     def has_permission(self, request, view):
#         return request.user.is_authenticated and request.user.role in ['admin', 'manager', 'staff']
    
    
# class IsOwnerOrSameCompany(permissions.BasePermission):
#     def has_object_permission(self, request, view, obj):
#         return request.user.is_authenticated and (obj == request.user or obj.company == request.user.company)   
#         # return obj.company == request.user.company    
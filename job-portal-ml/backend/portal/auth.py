from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import serializers, status
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication, default_user_authentication_rule
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
from .admin_mfa import verify_admin_code
from .models import CandidateProfile, RecruiterProfile, User
from .tasks import enqueue, send_notification_email

COOKIE = "workframe_refresh"
COOKIE_PATH = "/api/v1/auth/"


class AuthThrottle(AnonRateThrottle):
    scope = "auth"


class AccountInput(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, max_length=128, trim_whitespace=False, required=False)
    code = serializers.CharField(required=False, allow_blank=True, max_length=6, write_only=True)
    first_name = serializers.CharField(max_length=150, required=False)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    role = serializers.ChoiceField(choices=["candidate", "recruiter"], default="candidate")


def user_data(user):
    return {"id": user.id, "email": user.email, "first_name": user.first_name, "last_name": user.last_name,
            "role": user.role, "email_notifications": user.email_notifications}


def check_password(password, user):
    try:
        validate_password(password, user)
    except DjangoValidationError as exc:
        raise ValidationError({"password": exc.messages}) from exc


def refresh_cookie(response, token):
    response.set_cookie(COOKIE, token, httponly=True, secure=settings.SECURE_COOKIES, samesite="Lax",
                        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()), path=COOKIE_PATH)


@ensure_csrf_cookie
def csrf(request):
    from django.middleware.csrf import get_token
    return JsonResponse({"csrfToken": get_token(request)})


@method_decorator(csrf_protect, name="dispatch")
class Auth(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthThrottle]
    action = None

    def post(self, request):
        if self.action in ("login", "register", "forgot-password"):
            form = AccountInput(data=request.data)
            form.is_valid(raise_exception=True)
            data = form.validated_data
            email = data["email"].lower()
        if self.action == "register":
            if not data.get("first_name") or not data.get("password"):
                raise ValidationError("Enter your name and a password.")
            user = User(email=email, first_name=data["first_name"], last_name=data.get("last_name", ""), role=data["role"])
            check_password(data["password"], user)
            try:
                with transaction.atomic():
                    user.set_password(data["password"])
                    user.save()
                    profile = CandidateProfile if user.role == "candidate" else RecruiterProfile
                    profile.objects.create(user=user)
            except IntegrityError as exc:
                raise ValidationError({"email": "An account already uses this email."}) from exc
            token = signing.dumps({"user": str(user.pk), "email": user.email}, salt="verify-email")
            url = f"{settings.PUBLIC_URL}/verify-email?token={token}"
            enqueue(send_notification_email, str(user.pk), "Verify your Workframe email", url)
            return Response({"message": "Check your inbox for a verification link."}, status=201)
        if self.action == "verify-email":
            try:
                data = signing.loads(str(request.data.get("token", "")), salt="verify-email", max_age=86400)
                user = User.objects.get(pk=data["user"], email=data["email"], is_active=True)
            except (signing.BadSignature, User.DoesNotExist) as exc:
                raise ValidationError("This verification link is invalid or expired.") from exc
            user.is_verified = True
            user.save(update_fields=["is_verified"])
            return Response({"message": "Email verified. You can sign in."})
        if self.action == "login":
            user = authenticate(request, email=email, password=data.get("password", ""))
            if not user:
                raise AuthenticationFailed("Email or password is incorrect.")
            if not user.is_verified:
                raise AuthenticationFailed("Verify your email before signing in.")
            if not verify_admin_code(user, data.get("code")):
                raise AuthenticationFailed("Enter a valid administrator authentication code.")
            refresh = RefreshToken.for_user(user)
            response = Response({"access": str(refresh.access_token), "user": user_data(user)})
            refresh_cookie(response, str(refresh))
            return response
        if self.action == "refresh":
            try:
                with transaction.atomic():
                    token = RefreshToken(request.COOKIES.get(COOKIE, ""))
                    OutstandingToken.objects.select_for_update().get(jti=token["jti"])
                    user = User.objects.get(pk=token["user_id"])
                    if not default_user_authentication_rule(user) or not user.is_verified:
                        raise AuthenticationFailed("This account is unavailable.")
                    serializer = TokenRefreshSerializer(data={"refresh": request.COOKIES[COOKIE]})
                    serializer.is_valid(raise_exception=True)
            except (TokenError, User.DoesNotExist, OutstandingToken.DoesNotExist) as exc:
                raise AuthenticationFailed("Sign in again.") from exc
            response = Response({"access": serializer.validated_data["access"], "user": user_data(user)})
            refresh_cookie(response, serializer.validated_data["refresh"])
            return response
        if self.action == "logout":
            try:
                RefreshToken(request.COOKIES.get(COOKIE, "")).blacklist()
            except TokenError:
                pass
            response = Response(status=204)
            response.delete_cookie(COOKIE, path=COOKIE_PATH, samesite="Lax")
            return response
        if self.action == "forgot-password":
            user = User.objects.filter(email=email, is_active=True).first()
            if user:
                token = signing.dumps({"user": str(user.pk), "token": default_token_generator.make_token(user)},
                                      salt="password-reset")
                enqueue(send_notification_email, str(user.pk), "Reset your Workframe password",
                        f"{settings.PUBLIC_URL}/reset-password?token={token}")
            return Response({"message": "If that address belongs to an active account, a reset link will arrive shortly."})
        if self.action == "reset-password":
            password = serializers.CharField(max_length=128, trim_whitespace=False).run_validation(request.data.get("password"))
            try:
                data = signing.loads(str(request.data.get("token", "")), salt="password-reset", max_age=3600)
                with transaction.atomic():
                    user = User.objects.select_for_update().get(pk=data["user"], is_active=True)
                    if not default_token_generator.check_token(user, data["token"]):
                        raise ValidationError("This reset link is invalid or expired.")
                    check_password(password, user)
                    user.set_password(password)
                    user.save(update_fields=["password"])
                    for token in OutstandingToken.objects.filter(user=user):
                        BlacklistedToken.objects.get_or_create(token=token)
            except (signing.BadSignature, User.DoesNotExist) as exc:
                raise ValidationError("This reset link is invalid or expired.") from exc
            return Response({"message": "Password updated. Sign in with your new password."})
        return Response(status=status.HTTP_405_METHOD_NOT_ALLOWED)


class Me(APIView):
    def get(self, request):
        return Response(user_data(request.user))

    def patch(self, request):
        value = serializers.BooleanField().run_validation(request.data.get("email_notifications"))
        request.user.email_notifications = value
        request.user.save(update_fields=["email_notifications"])
        return self.get(request)

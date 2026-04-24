from decimal import Decimal,InvalidOperation
from typing import Any
from datetime import timedelta
from django.utils import timezone
from django.contrib import messages
from django.contrib.auth import authenticate, login,logout
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views import View

from .models import ATMAccount, Transaction, AtmRegister

MAX_ATTEMPTS: int = 3

def get_account(user):
    account, created = ATMAccount.objects.get_or_create(
        user=user,
        defaults={
            "pin": "",
            "balance": Decimal("0.00"),
            "failed_attempts": 0,
            "is_locked": False,
            "locked_at": None,
        }
    )
    return account

class GeneratePinView(LoginRequiredMixin, View):
    template_name = "user/generate_pin.html"

    def get(self, request):
        return render(request, self.template_name)

    def post(self, request):
        pin = request.POST.get("pin")

        if not pin:
            return render(request, self.template_name, {
                "message": "Please generate a PIN first."
            })

        if not pin.isdigit() or len(pin) != 4:
            return render(request, self.template_name, {
                "message": "PIN must be exactly 4 digits."
            })

        account = get_account(request.user)
        account.pin = pin
        account.save()

        return redirect("user:atm_login")

class RegisterView(View):
    template_name = "user/register.html"

    def get(self, request):
        return render(request, self.template_name)

    def post(self, request):
        first_name = request.POST.get("first_name")
        last_name = request.POST.get("last_name")
        email = request.POST.get("email")
        account_number = request.POST.get("account_number")
        password = request.POST.get("password")

        context = {
            "first_name": first_name,
            "last_name": last_name,
            "email": email,
            "account_number": account_number,
        }

        if not first_name or not last_name or not email or not account_number or not password:
            context["message"] = "All fields are required."
            return render(request, self.template_name, context)

        if len(account_number) != 16 or not account_number.isdigit():
            context["message"] = "Account number must be exactly 16 digits."
            return render(request, self.template_name, context)

        if len(password) < 4:
            context["message"] = "Password must be at least 4 characters."
            return render(request, self.template_name, context)

        if User.objects.filter(username=account_number).exists():
            context["message"] = "Account number already exists."
            return render(request, self.template_name, context)

        if User.objects.filter(email=email).exists() or AtmRegister.objects.filter(email=email).exists():
            context["message"] = "Email already exists."
            return render(request, self.template_name, context)

        user = User.objects.create_user(
            username=account_number,
            email=email,
            password=password
        )

        AtmRegister.objects.create(
            user=user,
            first_name=first_name,
            last_name=last_name,
            email=email,
            account_number=account_number
        )

        messages.success(request, "Registration successful. Please login.")
        return redirect("user:login")

class LoginView(View):
    template_name = "user/login.html"

    def get(self, request):
        return render(request, self.template_name)

    def post(self, request):
        account_number = request.POST.get("account_number")
        password = request.POST.get("password")

        user = authenticate(request, username=account_number, password=password)

        if user is not None:
            login(request, user)
            return redirect("user:generate_pin")

        return render(request, self.template_name, {
            "message": "Invalid account number or password."
        })

class AtmLoginView(View):
    template_name = "user/atm_login.html"
    lock_duration_seconds = 59

    def get_remaining_lock_seconds(self, account):
        if not account.is_locked or not account.locked_at:
            return 0

        unlock_time = account.locked_at + timedelta(seconds=self.lock_duration_seconds)
        remaining_seconds = int((unlock_time - timezone.now()).total_seconds())

        if remaining_seconds <= 0:
            account.is_locked = False
            account.failed_attempts = 0
            account.locked_at = None
            account.save()
            return 0

        return remaining_seconds

    def get(self, request, *args, **kwargs):
        account = get_account(request.user)
        remaining_seconds = self.get_remaining_lock_seconds(account)
        message = ""

        if remaining_seconds > 0:
            message = "Account locked. Try again later."

        return render(request, self.template_name, {
            "message": message,
            "is_locked": remaining_seconds > 0,
            "remaining_seconds": remaining_seconds,
        })

    def post(self, request, *args, **kwargs):
        account = get_account(request.user)
        remaining_seconds = self.get_remaining_lock_seconds(account)

        if remaining_seconds > 0:
            return render(request, self.template_name, {
                "message": "Account locked. Try again later.",
                "is_locked": True,
                "remaining_seconds": remaining_seconds,
            })

        entered_pin = request.POST.get("pin", "")

        if entered_pin == account.pin:
            request.session["is_logged_in"] = True
            account.failed_attempts = 0
            account.is_locked = False
            account.locked_at = None
            account.save()
            return redirect("user:menu")

        account.failed_attempts += 1

        if account.failed_attempts >= MAX_ATTEMPTS:
            account.is_locked = True
            account.locked_at = timezone.now()
            account.save()

            return render(request, self.template_name, {
                "message": "Account locked. Try again later.",
                "remaining_seconds": self.lock_duration_seconds,
            })

        remaining = MAX_ATTEMPTS - account.failed_attempts
        account.save()

        return render(request, self.template_name, {
            "message": f"Incorrect PIN. You have {remaining} attempt(s) left.",
            "remaining_seconds": 0,
        })

class MenuView(View):
    """
    Display the ATM main menu.
    """

    template_name = "user/menu.html"

    def get(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        """
        Show the ATM menu page.
        """
        if not request.session.get("is_logged_in"):
            return redirect("user:atm_login")
        return render(request, self.template_name)


class CheckBalanceView(View):
    """
    Display the current ATM account balance.
    """

    template_name = "user/check_balance.html"

    def get(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        """
        Show the current account balance.
        """
        if not request.session.get("is_logged_in"):
            return redirect("user:atm_login")

        account = get_account(request.user)
        return render(request, self.template_name, {"balance": account.balance})


class DepositView(View):
    """
    Handle money deposit operations.
    """

    template_name = "user/deposite.html"

    def get(self, request: HttpRequest) -> HttpResponse:
        """
        Display the deposit form.
        """
        if not request.session.get("is_logged_in"):
            return redirect("user:atm_login")
        return render(request, self.template_name)

    def post(self, request: HttpRequest) -> HttpResponse:
        """
        Process a deposit request.
        """
        if not request.session.get("is_logged_in"):
            return redirect("user:atm_login")

        account = get_account(request.user)
        message = ""
        amount_raw = request.POST.get("amount", "")

        try:
            amount = Decimal(amount_raw)

            if amount <= 0:
                message = "Amount must be greater than 0."
            else:
                account.balance += amount
                account.save()

                Transaction.objects.create(
                    account=account,
                    transaction_type="deposit",
                    amount=amount,
                )

                message = f"Deposit successful. Updated balance is: {account.balance}"

        except (InvalidOperation, TypeError):
            message = "Please enter a valid amount."

        return render(request, self.template_name, {"message": message})

class WithdrawView(View):
    """
    Handle money withdrawal operations with PIN verification.
    Lock account for 59 seconds after 3 wrong PIN attempts.
    """

    template_name = "user/withdraw.html"
    lock_duration_seconds = 59

    def get_remaining_lock_seconds(self, account):
        """
        Return remaining lock time in seconds.
        Auto-unlock account when time is completed.
        """
        if not account.is_locked or not account.locked_at:
            return 0

        unlock_time = account.locked_at + timedelta(seconds=self.lock_duration_seconds)
        remaining_seconds = int((unlock_time - timezone.now()).total_seconds())

        if remaining_seconds <= 0:
            account.is_locked = False
            account.failed_attempts = 0
            account.locked_at = None
            account.save()
            return 0

        return remaining_seconds

    def get(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        """
        Display the withdrawal form.
        """
        if not request.session.get("is_logged_in"):
            return redirect("user:atm_login")

        account = get_account(request.user)
        remaining_seconds = self.get_remaining_lock_seconds(account)
        message = ""

        if remaining_seconds > 0:
            message = "Account locked. Try again later."

        return render(request, self.template_name, {
            "message": message,
            "remaining_seconds": remaining_seconds,
        })

    def post(self, request: HttpRequest) -> HttpResponse:
        """
        Process a withdrawal request with PIN validation.
        """
        if not request.session.get("is_logged_in"):
            return redirect("user:atm_login")

        account = get_account(request.user)
        remaining_seconds = self.get_remaining_lock_seconds(account)

        if remaining_seconds > 0:
            return render(request, self.template_name, {
                "message": "Account locked. Try again later.",
                "remaining_seconds": remaining_seconds,
            })

        amount_raw = request.POST.get("amount", "")
        entered_pin = request.POST.get("pin", "")

        if entered_pin != account.pin:
            account.failed_attempts += 1

            if account.failed_attempts >= MAX_ATTEMPTS:
                account.is_locked = True
                account.locked_at = timezone.now()
                account.save()

                return render(request, self.template_name, {
                    "message": "Account locked. Try again later.",
                    "remaining_seconds": self.lock_duration_seconds,
                })

            remaining_attempts = MAX_ATTEMPTS - account.failed_attempts
            account.save()

            return render(request, self.template_name, {
                "message": f"Incorrect PIN. You have {remaining_attempts} attempt(s) left.",
                "remaining_seconds": 0,
            })

        account.failed_attempts = 0
        account.is_locked = False
        account.locked_at = None

        try:
            amount: Decimal = Decimal(amount_raw)

            if amount <= 0:
                message = "Amount must be greater than 0."
            elif amount > account.balance:
                message = "Insufficient balance."
            else:
                account.balance -= amount

                Transaction.objects.create(
                    account=account,
                    transaction_type="withdraw",
                    amount=amount,
                )

                message = f"Withdrawal successful. Current balance is: {account.balance}"

            account.save()

        except (InvalidOperation, TypeError):
            message = "Please enter a valid amount."
            account.save()

        return render(request, self.template_name, {
            "message": message,
            "remaining_seconds": 0,
        })

class MiniStatementView(View):
    """
    Display the list of ATM transactions.
    """

    template_name = "user/mini_statement.html"

    def get(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        """
        Show the mini statement page.
        """
        if not request.session.get("is_logged_in"):
            return redirect("user:atm_login")

        account = get_account(request.user)
        transactions = account.transactions.order_by("-created_at")

        return render(request, self.template_name, {"transactions": transactions})


class ChangePinView(View):
    """
    Handle ATM PIN change functionality.
    """

    template_name = "user/change_pin.html"

    def get(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        """
        Display the change PIN form.

        Args:
            request: The current HTTP request.
            *args: Additional positional arguments.
            **kwargs: Additional keyword arguments.

        Returns:
            HttpResponse: Rendered change PIN page or redirect to login.
        """
        if not request.session.get("is_logged_in"):
            return redirect("user:atm_login")
        return render(request, self.template_name)

    def post(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        """
        Process the PIN change request.

        Validates current PIN, new PIN format, and confirmation PIN
        before saving the updated PIN.

        Args:
            request: The current HTTP request.
            *args: Additional positional arguments.
            **kwargs: Additional keyword arguments.

        Returns:
            HttpResponse: Rendered change PIN page with status message.
        """
        if not request.session.get("is_logged_in"):
            return redirect("user:atm_login")

        account = get_account(request.user)
        message = ""

        current_pin = request.POST.get("current_pin", "")
        new_pin = request.POST.get("new_pin", "")
        confirm_pin = request.POST.get("confirm_pin", "")

        if current_pin != account.pin:
            message = "Current PIN is incorrect."
        elif not new_pin.isdigit() or len(new_pin) != 4:
            message = "New PIN must be exactly 4 digits."
        elif new_pin == current_pin:
            message = "New PIN must be different from current PIN."
        elif new_pin != confirm_pin:
            message = "New PIN and confirm PIN do not match."
        else:
            account.pin = new_pin
            account.save()
            message = "PIN changed successfully."

        return render(request, self.template_name, {"message": message})


class ExitView(View):
    """
    End the ATM session and display the exit page.
    """

    template_name = "user/exit.html"

    def get(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        """
        Log the user out of the ATM session.
        """
        request.session["is_logged_in"] = False
        return render(request, self.template_name)


class LogoutView(View):
    def get(self, request):
        request.session["is_logged_in"] = False
        logout(request)
        return redirect("user:login")
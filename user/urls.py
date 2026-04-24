from django.urls import path
from .views import (
    RegisterView,
    LoginView,
    AtmLoginView,
    MenuView,
    CheckBalanceView,
    DepositView,
    WithdrawView,
    MiniStatementView,
    ChangePinView,
    ExitView,
    GeneratePinView,
    LogoutView,
)

app_name = "user"

urlpatterns = [
    path("logout/", LogoutView.as_view(), name="logout"),
    path("generate-pin/", GeneratePinView.as_view(), name="generate_pin"),
    path('login/', LoginView.as_view(), name='login'),
    path("", RegisterView.as_view(), name="register"),
    path("login", LoginView.as_view(), name="login"),
    path("atm_login", AtmLoginView.as_view(), name="atm_login"),
    path("menu/", MenuView.as_view(), name="menu"),
    path("check-balance/", CheckBalanceView.as_view(), name="check_balance"),
    path("deposit/", DepositView.as_view(), name="deposit"),
    path("withdraw/", WithdrawView.as_view(), name="withdraw"),
    path("mini-statement/", MiniStatementView.as_view(), name="mini_statement"),
    path("change-pin/", ChangePinView.as_view(), name="change_pin"),
    path("exit/", ExitView.as_view(), name="exit"),
]
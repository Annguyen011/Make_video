"""FREE_ONLY policy.

V3 makes FREE_ONLY a hard constraint: no paid API call, no trial that can turn
into a paid one, no card, no quota bypass. Unknown pricing is never treated as
free. Remote data transfer needs explicit consent and a verified endpoint.
"""

from __future__ import annotations

from .errors import ErrorCode, StudioError, err
from .models import DataLocation, Pricing

FREE_ONLY = True
ALLOW_PAID = False
ALLOW_REMOTE_UPLOAD = False

# A provider may only be used automatically when its pricing is local compute
# or a documented free cap verified on the actual account.
AUTOMATICALLY_USABLE_PRICING = frozenset({Pricing.LOCAL_NO_API_FEE, Pricing.VERIFIED_FREE_CAP})


def ensure_free_policy(pricing: Pricing, free_cap_verified: bool = False) -> None:
    """Raise when a provider would violate the FREE_ONLY constraint."""
    if pricing == Pricing.LOCAL_NO_API_FEE:
        return
    if pricing == Pricing.VERIFIED_FREE_CAP and free_cap_verified:
        return
    if pricing == Pricing.PAID:
        raise err(
            ErrorCode.PAID_BLOCKED,
            "Provider này có phí. Chế độ FREE_ONLY chặn mọi yêu cầu trả phí.",
            "Chọn engine local miễn phí hoặc xác minh hạn mức miễn phí chính thức.",
        )
    raise err(
        ErrorCode.FREE_CAP_UNKNOWN,
        "Chưa xác minh được hạn mức miễn phí của provider này.",
        "Chỉ bật provider sau khi xác minh hạn mức miễn phí trên tài khoản thực tế.",
    )


def ensure_transfer_allowed(location: DataLocation, user_consent: bool) -> None:
    """Block remote/third-party transfer without explicit consent."""
    if location == DataLocation.LOCAL:
        return
    if not ALLOW_REMOTE_UPLOAD and not user_consent:
        raise err(
            ErrorCode.CLOUD_UPLOAD_NOT_APPROVED,
            "Chưa có sự đồng ý gửi dữ liệu ra khỏi máy.",
            "Bật đồng ý trong Cài đặt nếu bạn chủ động muốn dùng dịch vụ từ xa.",
        )
    if not user_consent:
        raise err(
            ErrorCode.REMOTE_CONSENT_REQUIRED,
            "Dịch vụ từ xa cần sự đồng ý rõ ràng từng lần.",
            "Xác nhận gửi dữ liệu trong hộp thoại trước khi chạy.",
        )


def is_automatically_usable(pricing: Pricing, free_cap_verified: bool) -> bool:
    return pricing in AUTOMATICALLY_USABLE_PRICING and (
        pricing != Pricing.VERIFIED_FREE_CAP or free_cap_verified
    )


def assert_hard_policy() -> None:
    if not FREE_ONLY or ALLOW_PAID:  # pragma: no cover - constant guard
        raise StudioError(
            code=ErrorCode.PAID_BLOCKED,
            message_vi="Cấu hình vi phạm chính sách FREE_ONLY cố định.",
        )

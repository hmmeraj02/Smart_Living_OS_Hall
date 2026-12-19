import re

DEFAULT_COUNTRY_CODE = '880'  # Bangladesh, used when no country can be found


def normalize_whatsapp_number(env, number, country=None):
    """Return a WhatsApp-ready number like ``+8801712345678`` or ``False``.

    Rules:
      * spaces, dashes, brackets, dots are removed
      * ``+8801712345678``      -> unchanged
      * ``+880 1712-345678``    -> ``+8801712345678``
      * ``8801712345678``       -> ``+8801712345678``
      * ``008801712345678``     -> ``+8801712345678``
      * ``01712345678``         -> ``+8801712345678``  (leading 0 removed)
      * ``+88001712345678``     -> ``+8801712345678``  (extra 0 after 880 removed)
    Country code for local numbers: the partner's country, else the
    company's country, else Bangladesh (+880).
    """
    if not number:
        return False
    raw = number.strip()
    digits = re.sub(r'\D', '', raw)
    if not digits:
        return False

    if raw.startswith('+'):
        international = digits
    elif digits.startswith('00'):
        international = digits[2:]
    else:
        country = country or env.company.country_id
        cc = str(country.phone_code) if country and country.phone_code else DEFAULT_COUNTRY_CODE
        if digits.startswith(cc) and len(digits) > len(cc) + 6:
            international = digits            # already has the country code
        else:
            international = cc + digits.lstrip('0')

    # Bangladesh: 880 + 0XXXXXXXXXX is a common typo -> drop the extra 0
    if international.startswith('8800'):
        international = '880' + international[4:].lstrip('0')

    # E.164 allows at most 15 digits; too short is certainly wrong
    if not (8 <= len(international) <= 15):
        return False
    return '+' + international

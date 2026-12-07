# -*- coding: utf-8 -*-
"""SHA-256 for recipe IDs and snapshot checksums in restricted ModSDK Python.

The portable path implements FIPS 180-4, sections 5 and 6.2. It preserves the
same digest as hashlib; it does not authenticate messages or replace a MAC.
"""
try:
    import hashlib
except ImportError:
    hashlib = None

MASK = 0xffffffff
K = (
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5,
    0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
    0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
    0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
    0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
    0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3,
    0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5,
    0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
    0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2)

def rotate(value, bits):
    return (value >> bits) | ((value << (32 - bits)) & MASK)

def portable_sha256_steps(data):
    message = bytearray(data)
    bit_length = len(message) * 8
    message.append(0x80)
    message.extend([0] * ((56 - len(message)) % 64))
    message.extend((bit_length >> shift) & 0xff for shift in range(56, -1, -8))
    state = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
             0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]
    for offset in range(0, len(message), 64):
        words = [(message[i] << 24) | (message[i + 1] << 16) |
                 (message[i + 2] << 8) | message[i + 3]
                 for i in range(offset, offset + 64, 4)]
        for index in range(16, 64):
            x, y = words[index - 15], words[index - 2]
            s0 = rotate(x, 7) ^ rotate(x, 18) ^ (x >> 3)
            s1 = rotate(y, 17) ^ rotate(y, 19) ^ (y >> 10)
            words.append((words[index - 16] + s0 + words[index - 7] + s1) & MASK)
        a, b, c, d, e, f, g, h = state
        for index in range(64):
            s1 = rotate(e, 6) ^ rotate(e, 11) ^ rotate(e, 25)
            choice = (e & f) ^ ((~e) & g)
            t1 = (h + s1 + choice + K[index] + words[index]) & MASK
            s0 = rotate(a, 2) ^ rotate(a, 13) ^ rotate(a, 22)
            majority = (a & b) ^ (a & c) ^ (b & c)
            a, b, c, d, e, f, g, h = ((t1 + s0 + majority) & MASK,
                                      a, b, c, (d + t1) & MASK, e, f, g)
        state = [(x + y) & MASK for x, y in zip(state, (a, b, c, d, e, f, g, h))]
        yield None
    yield ''.join('%08x' % word for word in state)

def sha256_hex(data):
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError('checksum input must be bytes')
    constructor = getattr(hashlib, 'sha256', None)
    if callable(constructor):
        return constructor(data).hexdigest()
    constructor = getattr(hashlib, 'new', None)
    if callable(constructor):
        try:
            return constructor('sha256', data).hexdigest()
        except (ValueError, TypeError, AttributeError, RuntimeError):
            pass
    return portable_sha256(data)

def recipe_fingerprint(data):
    """Non-security FNV-1a key. Provider checks collisions against full contents."""
    value=14695981039346656037
    for byte in bytearray(data):value=((value ^ byte)*1099511628211)&0xffffffffffffffff
    return '%016x' % value


def portable_sha256(data):
    for result in portable_sha256_steps(data):
        if result is not None:return result

def sha256_steps(data):
    """Same wire checksum, with a yield after every portable compression block."""
    if not isinstance(data,(bytes,bytearray)):raise TypeError('checksum input must be bytes')
    constructor=getattr(hashlib,'sha256',None)
    if callable(constructor):
        yield constructor(data).hexdigest();return
    constructor=getattr(hashlib,'new',None)
    if callable(constructor):
        try:result=constructor('sha256',data).hexdigest()
        except (ValueError,TypeError,AttributeError,RuntimeError):pass
        else:
            yield result;return
    for result in portable_sha256_steps(data):yield result

def checksum_steps(data,kind='sha256'):
    """Transport corruption check only; RPC sender validation supplies authority."""
    if kind=='sha256':
        for result in sha256_steps(data):yield result
    elif kind=='adler32':
        a=1;b=0
        for offset in range(0,len(data),512):
            for value in bytearray(data[offset:offset+512]):a+=value;b+=a
            a%=65521;b%=65521;yield None
        yield '%08x' % ((b<<16)|a)
    else:raise ValueError('unsupported transport checksum')

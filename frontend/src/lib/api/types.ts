/** Backend auth schemas — keep aligned with FastAPI `app/schemas/auth.py`. */

export type TokenResponse = {
  access_token: string;
  token_type: string;
};

export type UserResponse = {
  id: string;
  email: string;
  is_active: boolean;
  created_at: string;
};

export type UserRegisterPayload = {
  email: string;
  password: string;
};

export type UserLoginPayload = {
  email: string;
  password: string;
};

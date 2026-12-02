export type Role = "viewer" | "operator" | "admin";

export interface User {
  id: number;
  org_id: string;
  email: string;
  name: string;
  role: Role;
}

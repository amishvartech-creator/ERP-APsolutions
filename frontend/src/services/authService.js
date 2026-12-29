import apiClient from './apiClient';

export const authService = {
  async login(credentials) {
    const { data } = await apiClient.post('/auth/login', credentials);
    return data;
  },

  async register(payload) {
    const { data } = await apiClient.post('/auth/register', payload);
    return data;
  },

  async logout(refreshToken, allSessions = false) {
    const { data } = await apiClient.post('/auth/logout', {
      refresh_token: refreshToken,
      all_sessions: allSessions,
    });
    return data;
  },

  async getMe() {
    const { data } = await apiClient.get('/auth/me');
    return data;
  },

  async updateMe(payload) {
    const { data } = await apiClient.put('/auth/me', payload);
    return data;
  },

  async uploadAvatar(file) {
    const formData = new FormData();
    formData.append('file', file);
    const { data } = await apiClient.post('/auth/me/avatar', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return data;
  },

  async forgotPassword(email) {
    const { data } = await apiClient.post('/auth/forgot-password', { email });
    return data;
  },

  async resetPassword(payload) {
    const { data } = await apiClient.post('/auth/reset-password', payload);
    return data;
  },

  async changePassword(payload) {
    const { data } = await apiClient.post('/auth/change-password', payload);
    return data;
  },

  async listSessions() {
    const { data } = await apiClient.get('/auth/sessions');
    return data;
  },

  async revokeSession(sessionId) {
    const { data } = await apiClient.delete(`/auth/sessions/${sessionId}`);
    return data;
  },

  async listLoginActivity() {
    const { data } = await apiClient.get('/auth/login-activity');
    return data;
  },
};

export const userAdminService = {
  async listUsers(params) {
    const { data } = await apiClient.get('/users', { params });
    return data;
  },

  async createUser(payload) {
    const { data } = await apiClient.post('/users', payload);
    return data;
  },

  async updateUser(id, payload) {
    const { data } = await apiClient.put(`/users/${id}`, payload);
    return data;
  },

  async toggleStatus(id, is_active) {
    const { data } = await apiClient.patch(`/users/${id}/status`, { is_active });
    return data;
  },

  async deleteUser(id) {
    const { data } = await apiClient.delete(`/users/${id}`);
    return data;
  },

  async listRoles() {
    const { data } = await apiClient.get('/roles');
    return data;
  },

  async listPermissions() {
    const { data } = await apiClient.get('/roles/permissions');
    return data;
  },

  async updateRolePermissions(roleId, permission_codes) {
    const { data } = await apiClient.put(`/roles/${roleId}/permissions`, {
      permission_codes,
    });
    return data;
  },
};

import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE_URL = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const VUS = Number(__ENV.TARGET_VUS || '1');

export const options = {
  scenarios: {
    steady_circulation_read: {
      executor: 'constant-vus',
      vus: VUS,
      duration: '65s',
    },
  },
  thresholds: {
    http_req_duration: ['p(95)<500'],
    http_req_failed: ['rate<0.01'],
  },
};

export function setup() {
  const res = http.post(`${BASE_URL}/api/v1/auth/login`, {
    username: 'member@library.dev',
    password: 'library12345',
  });
  check(res, {
    'login succeeded (200)': (r) => r.status === 200,
    'access_token present': (r) => Boolean(r.json('access_token')),
  });
  return { token: res.json('access_token') };
}

export default function (data) {
  const res = http.get(`${BASE_URL}/api/v1/loans?page=1&size=20`, {
    headers: {
      Authorization: `Bearer ${data.token}`,
    },
  });
  check(res, {
    'GET /api/v1/loans is 200': (r) => r.status === 200,
    'response has items array': (r) => Array.isArray(r.json('items')),
  });
  sleep(0.1);
}

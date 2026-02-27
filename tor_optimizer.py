#!/usr/bin/env python3
"""
Tor Bridge Finder & Circuit Optimizer - نسخه ۲.۰
ابزار تست و بهینه‌سازی پل‌ها و مسیرهای Tor

قابلیت‌های نسخه ۲.۰:
- obfs4 و webtunnel bridges
- تست همزمان و async
- Latency دقیق‌تر (چند بار تست + jitter)
- نمایش کشور/GeoIP هر پل
- لیست Exit Nodeهای سریع از onionoo API
- امتیازدهی ترکیبی هوشمند
- تولید کانفیگ torrc با ClientTransportPlugin
- آمار و گزارش‌های جامع
"""

import asyncio
import socket
import time
import json
import re
import sys
import os
import urllib.request
import urllib.error
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional, Tuple
import subprocess
import argparse

# ─────────────────────────────────────────────────
# رنگ‌ها برای خروجی ترمینال
# ─────────────────────────────────────────────────
class Colors:
    GREEN   = '\033[92m'
    RED     = '\033[91m'
    YELLOW  = '\033[93m'
    BLUE    = '\033[94m'
    MAGENTA = '\033[95m'
    CYAN    = '\033[96m'
    WHITE   = '\033[97m'
    RESET   = '\033[0m'
    BOLD    = '\033[1m'
    DIM     = '\033[2m'

# ─────────────────────────────────────────────────
# پرچم‌های کشورها (emoji)
# ─────────────────────────────────────────────────
COUNTRY_FLAGS = {
    'US': '🇺🇸', 'DE': '🇩🇪', 'FR': '🇫🇷', 'NL': '🇳🇱', 'GB': '🇬🇧',
    'CA': '🇨🇦', 'SE': '🇸🇪', 'CH': '🇨🇭', 'AT': '🇦🇹', 'NO': '🇳🇴',
    'FI': '🇫🇮', 'DK': '🇩🇰', 'CZ': '🇨🇿', 'PL': '🇵🇱', 'RO': '🇷🇴',
    'BG': '🇧🇬', 'UA': '🇺🇦', 'RU': '🇷🇺', 'JP': '🇯🇵', 'AU': '🇦🇺',
    'SG': '🇸🇬', 'HK': '🇭🇰', 'TW': '🇹🇼', 'KR': '🇰🇷', 'IN': '🇮🇳',
    'BR': '🇧🇷', 'MX': '🇲🇽', 'AR': '🇦🇷', 'ZA': '🇿🇦', 'IL': '🇮🇱',
    'LU': '🇱🇺', 'IS': '🇮🇸', 'EE': '🇪🇪', 'LV': '🇱🇻', 'LT': '🇱🇹',
    'MD': '🇲🇩', 'HR': '🇭🇷', 'SK': '🇸🇰', 'HU': '🇭🇺', 'SI': '🇸🇮',
    'PT': '🇵🇹', 'ES': '🇪🇸', 'IT': '🇮🇹', 'BE': '🇧🇪', 'GR': '🇬🇷',
}

def get_flag(country_code: str) -> str:
    return COUNTRY_FLAGS.get(country_code.upper(), '🌍') if country_code else '🌍'


# ─────────────────────────────────────────────────
# GeoIP Lookup - بدون نیاز به کتابخانه خارجی
# ─────────────────────────────────────────────────
class GeoIPLookup:
    """دریافت اطلاعات جغرافیایی IP با ip-api.com (رایگان، بدون نیاز به API key)"""

    CACHE_FILE = Path.home() / '.tor_optimizer_geoip_cache.json'
    BATCH_SIZE = 100  # ip-api حداکثر 100 IP در یک بار

    def __init__(self):
        self.cache = self._load_cache()

    def _load_cache(self) -> Dict:
        if self.CACHE_FILE.exists():
            try:
                with open(self.CACHE_FILE, 'r') as f:
                    return json.load(f)
            except Exception:
                return {}
        return {}

    def _save_cache(self):
        try:
            with open(self.CACHE_FILE, 'w') as f:
                json.dump(self.cache, f)
        except Exception:
            pass

    def lookup_batch(self, ips: List[str]) -> Dict[str, Dict]:
        """لوکاپ دسته‌ای IP ها"""
        results = {}
        to_fetch = []

        for ip in ips:
            if ip in self.cache:
                results[ip] = self.cache[ip]
            else:
                to_fetch.append(ip)

        if not to_fetch:
            return results

        # ip-api.com - batch endpoint
        for i in range(0, len(to_fetch), self.BATCH_SIZE):
            batch = to_fetch[i:i + self.BATCH_SIZE]
            payload = json.dumps([
                {'query': ip, 'fields': 'status,country,countryCode,city,isp,query'}
                for ip in batch
            ]).encode('utf-8')

            try:
                req = urllib.request.Request(
                    'http://ip-api.com/batch?fields=status,country,countryCode,city,isp,query',
                    data=payload,
                    headers={'Content-Type': 'application/json'},
                    method='POST'
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode('utf-8'))

                for item in data:
                    ip_addr = item.get('query', '')
                    if item.get('status') == 'success':
                        geo = {
                            'country': item.get('country', 'Unknown'),
                            'country_code': item.get('countryCode', '??'),
                            'city': item.get('city', ''),
                            'isp': item.get('isp', ''),
                        }
                    else:
                        geo = {'country': 'Unknown', 'country_code': '??', 'city': '', 'isp': ''}

                    results[ip_addr] = geo
                    self.cache[ip_addr] = geo

            except Exception as e:
                # اگر API در دسترس نبود، مقدار خالی برمیگردونیم
                for ip_addr in batch:
                    results[ip_addr] = {'country': 'N/A', 'country_code': '??', 'city': '', 'isp': ''}

        self._save_cache()
        return results


# ─────────────────────────────────────────────────
# Exit Node Finder - از Tor Metrics / Onionoo API
# ─────────────────────────────────────────────────
class ExitNodeFinder:
    """دریافت و رتبه‌بندی Exit Nodeهای Tor بر اساس bandwidth"""

    # consensus_weight + advertised_bandwidth + uptime همه در یک request
    ONIONOO_URL = (
        'https://onionoo.torproject.org/details'
        '?type=relay&running=true&flag=Exit'
        '&fields=nickname,fingerprint,or_addresses,exit_policy_summary,'
        'bandwidth,consensus_weight,uptime,country,country_name,as_name'
        '&limit={limit}&order=-consensus_weight'
    )

    def __init__(self):
        self.geoip = GeoIPLookup()

    def fetch_exit_nodes(self, limit: int = 50) -> List[Dict]:
        """
        دریافت و رتبه‌بندی Exit Nodeها از Onionoo API.

        چرا TCP latency نداریم؟
        ─────────────────────────────────────────────────────────────
        OR portهای relay ها (9001، 9000، ...) فقط برای اتصال
        relay-to-relay و client-to-relay طراحی شدن و از طریق
        proxychains/SOCKS deny میشن. این یه محدودیت معماری Tor هست،
        نه یه باگ.

        به جاش از consensus_weight استفاده می‌کنیم که:
        - مستقیماً توسط Directory Authoritiesهای Tor محاسبه میشه
        - بازتاب‌دهنده واقعی ظرفیت و قابلیت اطمینان هر relay هست
        - همون معیاریه که خود Tor client برای انتخاب relay استفاده می‌کنه
        ─────────────────────────────────────────────────────────────
        """
        print(f"\n{Colors.CYAN}🔍 دریافت Exit Nodeهای سریع از Tor Metrics...{Colors.RESET}", flush=True)

        try:
            url = self.ONIONOO_URL.format(limit=limit)
            req = urllib.request.Request(url, headers={'User-Agent': 'TorOptimizer/2.0'})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode('utf-8'))

            relays = data.get('relays', [])
            nodes = []

            for relay in relays:
                bw = relay.get('bandwidth', {})
                bw_val = bw.get('advertised', 0) or bw.get('observed', 0) or 0

                # consensus_weight = وزن این relay در شبکه Tor (هرچه بالاتر = سریع‌تر)
                cw = relay.get('consensus_weight', 0) or 0

                # uptime (اگر موجود باشد)
                uptime_data = relay.get('uptime', {})
                uptime_pct = 0
                if isinstance(uptime_data, dict):
                    days = uptime_data.get('1_month', {})
                    if isinstance(days, dict):
                        uptime_pct = days.get('mean', 0) or 0

                or_addrs = relay.get('or_addresses', [])
                ip = ''
                for addr in or_addrs:
                    if ':' in addr and not addr.startswith('['):
                        ip = addr.rsplit(':', 1)[0]
                        break

                nodes.append({
                    'nickname': relay.get('nickname', 'Unknown'),
                    'fingerprint': relay.get('fingerprint', ''),
                    'ip': ip,
                    'bandwidth_kb': bw_val // 1024,
                    'consensus_weight': cw,
                    'uptime_pct': round(uptime_pct * 100, 1) if uptime_pct else None,
                    'country': relay.get('country', '??').upper(),
                    'country_name': relay.get('country_name', 'Unknown'),
                    'as_name': relay.get('as_name', ''),
                    'exit_policy': relay.get('exit_policy_summary', {}),
                })

            print(f"{Colors.GREEN}✓ {len(nodes)} exit node دریافت شد{Colors.RESET}")
            return nodes

        except urllib.error.URLError as e:
            print(f"{Colors.RED}✗ خطا در اتصال به Onionoo API: {e}{Colors.RESET}")
            return []
        except Exception as e:
            print(f"{Colors.RED}✗ خطای غیرمنتظره: {e}{Colors.RESET}")
            return []

    def get_best_exit_nodes(self, nodes: List[Dict], top_n: int = 10) -> List[Dict]:
        """
        رتبه‌بندی هوشمند exit nodeها بر اساس داده‌های Onionoo
        (بدون TCP latency که از طریق Tor قابل اندازه‌گیری نیست)

        امتیازدهی:
          consensus_weight  60%  ← همون معیار خود Tor
          advertised_bw     40%  ← bandwidth واقعی relay
        """
        valid = [n for n in nodes if n['consensus_weight'] > 0 or n['bandwidth_kb'] > 0]
        if not valid:
            return []

        max_cw = max(n['consensus_weight'] for n in valid) or 1
        max_bw = max(n['bandwidth_kb']    for n in valid) or 1

        for node in valid:
            cw_score = (node['consensus_weight'] / max_cw) * 60
            bw_score = (node['bandwidth_kb']    / max_bw) * 40
            node['score'] = cw_score + bw_score

        return sorted(valid, key=lambda x: x['score'], reverse=True)[:top_n]

    def print_exit_nodes(self, nodes: List[Dict]):
        """نمایش جدول exit nodeها"""
        if not nodes:
            print(f"\n{Colors.RED}✗ هیچ exit node سریعی پیدا نشد{Colors.RESET}")
            return

        print(f"\n{Colors.BOLD}{'='*90}{Colors.RESET}")
        print(f"{Colors.BOLD}🚀 بهترین Exit Nodeها  (consensus_weight + bandwidth){Colors.RESET}")
        print(f"{Colors.BOLD}{'='*90}{Colors.RESET}")
        print(f"\n  {'#':>2}  {'نام':20s}  {'کشور':22s}  {'Bandwidth':>12}  {'Cons.Weight':>12}  {'امتیاز':>7}  ISP")
        print(f"  {'─'*2}  {'─'*20}  {'─'*22}  {'─'*12}  {'─'*12}  {'─'*7}  {'─'*25}")

        for i, node in enumerate(nodes, 1):
            flag        = get_flag(node.get('country', ''))
            country_str = f"{flag} {node.get('country_name', 'Unknown')[:18]}"
            bw          = node['bandwidth_kb']
            cw          = node['consensus_weight']
            score       = node.get('score', 0)
            isp         = node.get('as_name', '')[:25]

            bw_str      = f"{bw/1024:.1f} MB/s" if bw >= 1024 else f"{bw} KB/s"
            bw_color    = Colors.GREEN if bw >= 10240 else (Colors.YELLOW if bw >= 2048 else Colors.RESET)
            cw_color    = Colors.GREEN if cw >= 3000  else (Colors.YELLOW if cw >= 500  else Colors.RESET)

            print(f"  {i:>2}. {Colors.BOLD}{node['nickname'][:20]:20s}{Colors.RESET}  "
                  f"{country_str:22s}  "
                  f"{bw_color}{bw_str:>12s}{Colors.RESET}  "
                  f"{cw_color}{cw:>12,}{Colors.RESET}  "
                  f"{Colors.BOLD}{score:>7.1f}{Colors.RESET}  "
                  f"{Colors.DIM}{isp}{Colors.RESET}")

        print(f"\n{Colors.DIM}  امتیاز: consensus_weight(60%) + bandwidth(40%)")
        print(f"  consensus_weight = وزن relay در شبکه Tor (همون معیار خود Tor client){Colors.RESET}")


# ─────────────────────────────────────────────────
# Bridge Tester - بهبود یافته با multi-trial
# ─────────────────────────────────────────────────
class BridgeTester:
    """تست‌کننده پل‌های Tor با latency دقیق‌تر"""

    def __init__(self, timeout: int = 10, verbose: bool = True, trials: int = 3):
        self.timeout = timeout
        self.verbose = verbose
        self.trials = trials        # تعداد دفعات تست برای دقت بیشتر
        self.results = []
        self.stats = {
            'total': 0,
            'alive': 0,
            'dead': 0,
            'obfs4_alive': 0,
            'webtunnel_alive': 0,
            'errors': []
        }
        self.geoip = GeoIPLookup()

    def parse_bridge(self, bridge_line: str) -> Optional[Dict]:
        """پارس کردن خط پل"""
        bridge_line = bridge_line.strip()

        obfs4_pattern = r'obfs4\s+(\S+):(\d+)\s+(\S+)\s+(cert=\S+)\s+(iat-mode=\d+)'
        webtunnel_pattern = r'webtunnel\s+(\S+):(\d+)\s+(\S+)\s+(url=\S+)'

        obfs4_match = re.match(obfs4_pattern, bridge_line)
        if obfs4_match:
            return {
                'type': 'obfs4',
                'ip': obfs4_match.group(1),
                'port': int(obfs4_match.group(2)),
                'fingerprint': obfs4_match.group(3),
                'cert': obfs4_match.group(4),
                'iat_mode': obfs4_match.group(5),
                'raw': bridge_line
            }

        webtunnel_match = re.match(webtunnel_pattern, bridge_line)
        if webtunnel_match:
            return {
                'type': 'webtunnel',
                'ip': webtunnel_match.group(1),
                'port': int(webtunnel_match.group(2)),
                'fingerprint': webtunnel_match.group(3),
                'url': webtunnel_match.group(4),
                'raw': bridge_line
            }

        return None

    async def test_connection_multi(self, ip: str, port: int) -> Tuple[bool, float, float, float]:
        """
        تست اتصال TCP به پل - چند بار برای دقت بیشتر
        Returns: (is_alive, best_latency, avg_latency, jitter)
        """
        latencies = []

        for trial in range(self.trials):
            start_time = time.time()
            try:
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(ip, port),
                    timeout=self.timeout
                )
                latency = (time.time() - start_time) * 1000
                latencies.append(latency)
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass
                # کمی صبر بین تست‌ها
                if trial < self.trials - 1:
                    await asyncio.sleep(0.1)
            except (asyncio.TimeoutError, OSError, ConnectionRefusedError):
                pass  # این تلاش شکست خورد، ادامه می‌دهیم

        if not latencies:
            return False, -1, -1, -1

        best = min(latencies)
        avg = sum(latencies) / len(latencies)
        jitter = max(latencies) - min(latencies) if len(latencies) > 1 else 0.0
        return True, best, avg, jitter

    async def test_bridge(self, bridge: Dict) -> Dict:
        """تست یک پل"""
        if self.verbose:
            print(
                f"{Colors.CYAN}Testing {bridge['type']:10s} │ "
                f"{bridge['ip']:15s}:{bridge['port']:<5d}",
                end=' ', flush=True
            )

        is_alive, best_lat, avg_lat, jitter = await self.test_connection_multi(bridge['ip'], bridge['port'])

        result = {
            **bridge,
            'alive': is_alive,
            'latency': best_lat,       # بهترین latency
            'avg_latency': avg_lat,    # میانگین
            'jitter': jitter,          # نوسان
            'trials': self.trials,
            'tested_at': datetime.now().isoformat()
        }

        # آپدیت آمار
        self.stats['total'] += 1
        if is_alive:
            self.stats['alive'] += 1
            if bridge['type'] == 'obfs4':
                self.stats['obfs4_alive'] += 1
            elif bridge['type'] == 'webtunnel':
                self.stats['webtunnel_alive'] += 1
        else:
            self.stats['dead'] += 1

        if self.verbose:
            if is_alive:
                lat_color  = Colors.GREEN if best_lat < 200 else (Colors.YELLOW if best_lat < 500 else Colors.RED)
                jit_color  = Colors.GREEN if jitter   < 30  else (Colors.YELLOW if jitter   < 80  else Colors.RED)
                print(
                    f"{Colors.GREEN}✓{Colors.RESET} "
                    f"{lat_color}best:{best_lat:>5.0f}ms{Colors.RESET}  "
                    f"{Colors.DIM}avg:{avg_lat:>5.0f}ms{Colors.RESET}  "
                    f"{jit_color}jitter:{jitter:>4.0f}ms{Colors.RESET}"
                )
            else:
                print(f"{Colors.RED}✗ Dead{Colors.RESET}")

        return result

    async def test_bridges(self, bridges: List[str]) -> List[Dict]:
        """تست همه پل‌ها به صورت همزمان"""
        parsed_bridges = []
        for bridge_line in bridges:
            bridge = self.parse_bridge(bridge_line)
            if bridge:
                parsed_bridges.append(bridge)
            else:
                print(f"{Colors.YELLOW}Warning: Could not parse: {bridge_line[:60]}{Colors.RESET}")

        print(f"\n{Colors.BOLD}Testing {len(parsed_bridges)} bridges ({self.trials} trials each)...{Colors.RESET}\n")

        tasks = [self.test_bridge(bridge) for bridge in parsed_bridges]
        self.results = await asyncio.gather(*tasks)

        # اضافه کردن GeoIP به نتایج
        await self._enrich_with_geoip()

        return self.results

    async def _enrich_with_geoip(self):
        """اضافه کردن اطلاعات GeoIP به نتایج پل‌ها"""
        ips = [r['ip'] for r in self.results]
        if not ips:
            return

        print(f"\n{Colors.CYAN}🌍 دریافت اطلاعات GeoIP...{Colors.RESET}", end=' ', flush=True)
        try:
            geo_data = self.geoip.lookup_batch(ips)
            for result in self.results:
                geo = geo_data.get(result['ip'], {})
                result['country'] = geo.get('country', 'Unknown')
                result['country_code'] = geo.get('country_code', '??')
                result['city'] = geo.get('city', '')
                result['isp'] = geo.get('isp', '')
            print(f"{Colors.GREEN}✓{Colors.RESET}")
        except Exception as e:
            print(f"{Colors.YELLOW}⚠ {e}{Colors.RESET}")
            for result in self.results:
                result['country'] = 'N/A'
                result['country_code'] = '??'

    def get_alive_bridges(self) -> List[Dict]:
        return [b for b in self.results if b['alive']]

    def get_best_bridges(self, limit: int = 5, bridge_type: Optional[str] = None) -> List[Dict]:
        """دریافت بهترین پل‌ها با امتیازدهی ترکیبی"""
        alive = self.get_alive_bridges()
        if bridge_type:
            alive = [b for b in alive if b['type'] == bridge_type]

        if not alive:
            return []

        max_lat = max(b['latency'] for b in alive) or 1
        max_jit = max(b['jitter'] for b in alive if b['jitter'] >= 0) or 1

        def score(b):
            lat_score = (1 - b['latency'] / max_lat) * 70
            jit_score = (1 - max(b['jitter'], 0) / max_jit) * 30
            return lat_score + jit_score

        return sorted(alive, key=score, reverse=True)[:limit]

    def get_statistics(self) -> Dict:
        alive = self.get_alive_bridges()
        if alive:
            latencies = [b['latency'] for b in alive]
            jitters   = [b['jitter']  for b in alive if b['jitter'] >= 0]
            avg_latency = sum(latencies) / len(latencies)
            min_latency = min(latencies)
            max_latency = max(latencies)
            avg_jitter  = sum(jitters) / len(jitters) if jitters else 0
        else:
            avg_latency = min_latency = max_latency = avg_jitter = 0

        return {
            **self.stats,
            'success_rate': (self.stats['alive'] / self.stats['total'] * 100) if self.stats['total'] > 0 else 0,
            'avg_latency': avg_latency,
            'min_latency': min_latency,
            'max_latency': max_latency,
            'avg_jitter': avg_jitter,
        }


# ─────────────────────────────────────────────────
# Circuit Optimizer
# ─────────────────────────────────────────────────
class CircuitOptimizer:
    """بهینه‌ساز مسیرهای Tor"""

    def __init__(self):
        self.control_port = 9051
        self.control_password = None
        self.obfs4_path = "/usr/local/bin/obfs4proxy"
        self.webtunnel_path = "/usr/local/bin/webtunnel"

    def check_transport_plugins(self) -> Dict[str, bool]:
        checks = {}
        checks['obfs4'] = os.path.exists(self.obfs4_path) and os.access(self.obfs4_path, os.X_OK)
        checks['webtunnel'] = os.path.exists(self.webtunnel_path) and os.access(self.webtunnel_path, os.X_OK)
        return checks

    def connect_to_tor(self) -> bool:
        try:
            result = subprocess.run(['pgrep', '-x', 'tor'], capture_output=True, text=True)
            return result.returncode == 0
        except Exception:
            return False

    def suggest_optimizations(self, bridges: List[Dict], stats: Dict) -> Dict:
        alive_bridges = [b for b in bridges if b.get('alive')]
        best_bridges  = sorted(alive_bridges, key=lambda x: x['latency'])[:5]

        suggestions = {
            'summary': {
                'total_bridges': stats['total'],
                'alive_bridges': stats['alive'],
                'dead_bridges': stats['dead'],
                'success_rate': f"{stats['success_rate']:.1f}%",
                'avg_latency': f"{stats['avg_latency']:.0f}ms" if stats['avg_latency'] > 0 else "N/A",
                'avg_jitter': f"{stats.get('avg_jitter', 0):.0f}ms",
            },
            'by_type': {
                'obfs4': {
                    'alive': stats['obfs4_alive'],
                    'total': len([b for b in bridges if b['type'] == 'obfs4'])
                },
                'webtunnel': {
                    'alive': stats['webtunnel_alive'],
                    'total': len([b for b in bridges if b['type'] == 'webtunnel'])
                }
            },
            'recommended_bridges': best_bridges,
            'tips': [],
            'warnings': []
        }

        if stats['alive'] == 0:
            suggestions['warnings'].append("⚠️  هیچ پل سالمی پیدا نشد!")
            suggestions['tips'].append("🔄 پل‌های جدید از torproject.org دریافت کنید")
            suggestions['tips'].append("📧 Email: bridges@torproject.org")
            suggestions['tips'].append("💬 Telegram: @GetBridgesBot")
        elif stats['alive'] < 3:
            suggestions['warnings'].append("⚠️  تعداد پل‌های سالم کم است")
            suggestions['tips'].append("📌 حداقل 3-5 پل سالم برای اتصال پایدار توصیه می‌شود")

        avg_lat = stats['avg_latency']
        avg_jit = stats.get('avg_jitter', 0)

        if avg_lat > 1000:
            suggestions['warnings'].append(f"⚠️  Latency بالا: {avg_lat:.0f}ms")
            suggestions['tips'].append("🌍 پل‌های نزدیک‌تر به موقعیت جغرافیایی خود انتخاب کنید")
        elif avg_lat < 200:
            suggestions['tips'].append(f"✅ Latency عالی: {avg_lat:.0f}ms")
        elif avg_lat < 500:
            suggestions['tips'].append(f"✓ Latency خوب: {avg_lat:.0f}ms")

        if avg_jit > 100:
            suggestions['warnings'].append(f"⚠️  Jitter بالا ({avg_jit:.0f}ms) - اتصال ناپایدار")
        elif avg_jit < 30:
            suggestions['tips'].append(f"✅ Jitter پایین: {avg_jit:.0f}ms - اتصال پایدار")

        obfs4_alive     = stats['obfs4_alive']
        webtunnel_alive = stats['webtunnel_alive']
        if obfs4_alive > 0 and webtunnel_alive == 0:
            suggestions['tips'].append("ℹ️  فقط obfs4 bridges فعال (سریع‌تر اما قابل شناسایی‌تر)")
        elif webtunnel_alive > 0 and obfs4_alive == 0:
            suggestions['tips'].append("ℹ️  فقط webtunnel bridges فعال (امن‌تر اما ممکن است کندتر)")
        elif obfs4_alive > 0 and webtunnel_alive > 0:
            suggestions['tips'].append("✅ ترکیب خوبی از obfs4 و webtunnel - بهترین تعادل سرعت/امنیت")

        return suggestions


# ─────────────────────────────────────────────────
# توابع کمکی
# ─────────────────────────────────────────────────
def print_banner():
    banner = f"""
{Colors.MAGENTA}{Colors.BOLD}
╔═══════════════════════════════════════════════════════════════════════╗
║                                                                       ║
║          🧅  Tor Bridge Finder & Circuit Optimizer  v2.0  🚀          ║
║                                                                       ║
║     ابزار تست و بهینه‌سازی پل‌ها و Exit Nodeهای Tor                   ║
║                                                                       ║
╚═══════════════════════════════════════════════════════════════════════╝
{Colors.RESET}
{Colors.DIM}v2.0 | GeoIP + Jitter + Exit Nodes | Python 3.7+{Colors.RESET}
"""
    print(banner)


def generate_torrc_config(bridges: List[Dict], optimizer: CircuitOptimizer, output_file: str = "torrc_bridges"):
    """تولید کانفیگ torrc"""
    output_path = Path.home() / output_file
    plugin_checks = optimizer.check_transport_plugins()

    obfs4_bridges    = [b for b in bridges if b['type'] == 'obfs4']
    webtunnel_bridges = [b for b in bridges if b['type'] == 'webtunnel']

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("#" + "="*70 + "\n")
        f.write("# Tor Bridge Configuration\n")
        f.write("# Generated by Tor Bridge Finder & Circuit Optimizer v2.0\n")
        f.write(f"# Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"# Total bridges: {len(bridges)}\n")
        f.write("#" + "="*70 + "\n\n")
        f.write("UseBridges 1\n\n")
        f.write("# Client Transport Plugins\n")

        if obfs4_bridges:
            status = "✓" if plugin_checks.get('obfs4', False) else "✗"
            f.write(f"# {status} obfs4proxy: {optimizer.obfs4_path}\n")
            f.write(f"ClientTransportPlugin obfs4 exec {optimizer.obfs4_path}\n")

        if webtunnel_bridges:
            status = "✓" if plugin_checks.get('webtunnel', False) else "✗"
            f.write(f"# {status} webtunnel: {optimizer.webtunnel_path}\n")
            f.write(f"ClientTransportPlugin webtunnel exec {optimizer.webtunnel_path}\n")

        f.write("\n")

        for section_bridges, label in [(obfs4_bridges, 'obfs4'), (webtunnel_bridges, 'webtunnel')]:
            if section_bridges:
                f.write("#" + "-"*70 + "\n")
                f.write(f"# {label} Bridges ({len(section_bridges)} bridges - sorted by score)\n")
                f.write("#" + "-"*70 + "\n\n")
                for i, bridge in enumerate(section_bridges, 1):
                    geo = f"{get_flag(bridge.get('country_code',''))} {bridge.get('country','Unknown')}"
                    f.write(f"# Bridge {i} │ best:{bridge['latency']:.0f}ms avg:{bridge.get('avg_latency',0):.0f}ms "
                            f"jitter:{bridge.get('jitter',0):.0f}ms │ {geo}\n")
                    f.write(f"Bridge {bridge['raw']}\n\n")

        f.write("#" + "="*70 + "\n")
        f.write("# نصب:\n")
        f.write(f"#   sudo cat {output_file} >> /etc/tor/torrc\n")
        f.write("#   sudo systemctl restart tor\n")
        f.write("#   nyx  # برای مانیتورینگ\n")

    print(f"\n{Colors.GREEN}✓ Torrc config: {Colors.BOLD}{output_path}{Colors.RESET}")

    if not plugin_checks.get('obfs4', False) and obfs4_bridges:
        print(f"{Colors.YELLOW}⚠  obfs4proxy نصب نیست: sudo apt install obfs4proxy{Colors.RESET}")
    if not plugin_checks.get('webtunnel', False) and webtunnel_bridges:
        print(f"{Colors.YELLOW}⚠  webtunnel نصب نیست{Colors.RESET}")

    return output_path


# ─────────────────────────────────────────────────
# main
# ─────────────────────────────────────────────────
async def main():
    parser = argparse.ArgumentParser(
        description='Tor Bridge Tester and Circuit Optimizer v2.0',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
مثال‌های استفاده:
  # تست پل‌ها از فایل + نمایش GeoIP
  ./tor_optimizer.py -f bridges.txt

  # تست با ۵ بار اندازه‌گیری latency (دقیق‌تر)
  ./tor_optimizer.py -f bridges.txt --trials 5

  # نمایش Exit Nodeهای سریع
  ./tor_optimizer.py --exit-nodes

  # Exit Nodeها + تست پل‌ها با هم
  ./tor_optimizer.py -f bridges.txt --exit-nodes

  # تولید کانفیگ torrc
  ./tor_optimizer.py -f bridges.txt --generate-config

  # ذخیره نتایج JSON
  ./tor_optimizer.py -f bridges.txt -o results.json

دریافت پل‌های جدید:
  • https://bridges.torproject.org/
  • Email: bridges@torproject.org
  • Telegram: @GetBridgesBot
        """
    )

    parser.add_argument('-f', '--file',
                        help='مسیر فایل حاوی خطوط پل (هر پل در یک خط)')
    parser.add_argument('-t', '--timeout', type=int, default=10,
                        help='timeout اتصال به ثانیه (پیش‌فرض: 10)')
    parser.add_argument('--trials', type=int, default=3,
                        help='تعداد دفعات تست هر پل برای دقت بیشتر (پیش‌فرض: 3)')
    parser.add_argument('-n', '--top-n', type=int, default=5,
                        help='تعداد بهترین پل‌ها برای نمایش (پیش‌فرض: 5)')
    parser.add_argument('-o', '--output', default='bridge_results.json',
                        help='مسیر فایل خروجی JSON')
    parser.add_argument('--generate-config', action='store_true',
                        help='تولید فایل کانفیگ torrc')
    parser.add_argument('--config-name', default='torrc_bridges',
                        help='نام فایل کانفیگ torrc')
    parser.add_argument('--exit-nodes', action='store_true',
                        help='نمایش لیست Exit Nodeهای سریع از Tor Metrics')
    parser.add_argument('--exit-limit', type=int, default=50,
                        help='تعداد exit nodeها برای بررسی (پیش‌فرض: 50)')
    parser.add_argument('--exit-top', type=int, default=10,
                        help='تعداد بهترین exit nodeها برای نمایش (پیش‌فرض: 10)')
    parser.add_argument('--quiet', action='store_true',
                        help='حالت ساکت')
    parser.add_argument('--obfs4-only', action='store_true')
    parser.add_argument('--webtunnel-only', action='store_true')

    args = parser.parse_args()

    if not args.quiet:
        print_banner()

    # ─── بخش Exit Nodes ───
    if args.exit_nodes:
        finder = ExitNodeFinder()
        nodes = finder.fetch_exit_nodes(limit=args.exit_limit)
        if nodes:
            best = finder.get_best_exit_nodes(nodes, top_n=args.exit_top)
            finder.print_exit_nodes(best)

            # ذخیره نتایج exit nodeها
            exit_output = Path.home() / 'exit_nodes_results.json'
            with open(exit_output, 'w', encoding='utf-8') as f:
                json.dump({'nodes': best, 'tested_at': datetime.now().isoformat()},
                          f, indent=2, ensure_ascii=False)
            if not args.quiet:
                print(f"\n{Colors.GREEN}✓ نتایج exit nodeها: {Colors.BOLD}{exit_output}{Colors.RESET}")

        if not args.file:
            return

    # ─── بخش Bridges ───
    if not args.file and not args.exit_nodes:
        if not args.quiet:
            print(f"{Colors.YELLOW}⚠  فایل پل مشخص نشده. استفاده از پل‌های نمونه...{Colors.RESET}\n")
        bridges = [
            "obfs4 192.95.36.142:443 CDF2E852BF539B82BD10E27E9115A31734E378C2 cert=qUVQ0srL1JI/vO6V6m/24anYXiJD3QP2HgzUKQtQ7GRqqUvs7P+tG43RtAqdhLOALP7DJQ iat-mode=1",
            "obfs4 193.11.166.194:27015 2D82C2E354D531A68469ADF7F878FA6060C6BACA cert=4TLQPJrTSaDffMK7Nbao6LC7G9OW/NHkUwIdjLSS3KYf0Nv4/nQiiI8dY2TcsQx01NniOg iat-mode=0",
            "webtunnel 141.148.72.33:443 B9CFEC17E6FE3A2B0CF9D59BA54C62DC5081E2F0 url=https://tahiti.cocodude.com.au/"
        ]
    elif args.file:
        bridge_file = Path(args.file)
        if not bridge_file.exists():
            print(f"{Colors.RED}✗ فایل پیدا نشد: {args.file}{Colors.RESET}")
            sys.exit(1)
        with open(bridge_file, 'r', encoding='utf-8') as f:
            bridges = [line.strip() for line in f if line.strip() and not line.startswith('#')]
        if not args.quiet:
            print(f"{Colors.GREEN}✓{Colors.RESET} {len(bridges)} پل از فایل: {Colors.BOLD}{bridge_file}{Colors.RESET}\n")
    else:
        return

    if not bridges:
        print(f"{Colors.RED}✗ هیچ پلی برای تست پیدا نشد!{Colors.RESET}")
        sys.exit(1)

    if not args.quiet:
        print(f"\n{Colors.BOLD}{'='*70}{Colors.RESET}")
        print(f"{Colors.BOLD}🔍 شروع تست پل‌ها ({args.trials} بار هر پل)...{Colors.RESET}")
        print(f"{Colors.BOLD}{'='*70}{Colors.RESET}\n")

    tester = BridgeTester(timeout=args.timeout, verbose=not args.quiet, trials=args.trials)
    results = await tester.test_bridges(bridges)

    if args.obfs4_only:
        results = [r for r in results if r['type'] == 'obfs4']
    elif args.webtunnel_only:
        results = [r for r in results if r['type'] == 'webtunnel']

    stats         = tester.get_statistics()
    best_bridges  = tester.get_best_bridges(limit=args.top_n)

    if not args.quiet:
        print(f"\n{Colors.BOLD}{'='*70}{Colors.RESET}")
        print(f"{Colors.BOLD}📊 خلاصه نتایج{Colors.RESET}")
        print(f"{Colors.BOLD}{'='*70}{Colors.RESET}\n")

        suc_color = Colors.GREEN if stats['success_rate'] > 50 else (Colors.YELLOW if stats['success_rate'] > 20 else Colors.RED)
        print(f"  {Colors.CYAN}●{Colors.RESET} کل:            {Colors.BOLD}{stats['total']}{Colors.RESET}")
        print(f"  {Colors.GREEN}●{Colors.RESET} زنده:          {Colors.GREEN}{Colors.BOLD}{stats['alive']}{Colors.RESET} {Colors.DIM}({suc_color}{stats['success_rate']:.1f}%{Colors.RESET}{Colors.DIM}){Colors.RESET}")
        print(f"  {Colors.RED}●{Colors.RESET} مرده:          {Colors.RED}{Colors.BOLD}{stats['dead']}{Colors.RESET}")

        if stats['alive'] > 0:
            print(f"\n  {Colors.CYAN}●{Colors.RESET} میانگین latency:   {Colors.BOLD}{stats['avg_latency']:.0f}ms{Colors.RESET}")
            print(f"  {Colors.CYAN}●{Colors.RESET} کمترین latency:    {Colors.GREEN}{stats['min_latency']:.0f}ms{Colors.RESET}")
            print(f"  {Colors.CYAN}●{Colors.RESET} بیشترین latency:   {Colors.RED}{stats['max_latency']:.0f}ms{Colors.RESET}")
            print(f"  {Colors.CYAN}●{Colors.RESET} میانگین jitter:    {Colors.BOLD}{stats['avg_jitter']:.0f}ms{Colors.RESET}")

        print(f"\n  {Colors.MAGENTA}▸{Colors.RESET} obfs4:         {Colors.BOLD}{stats['obfs4_alive']}{Colors.RESET} / {len([b for b in results if b['type'] == 'obfs4'])}")
        print(f"  {Colors.MAGENTA}▸{Colors.RESET} webtunnel:     {Colors.BOLD}{stats['webtunnel_alive']}{Colors.RESET} / {len([b for b in results if b['type'] == 'webtunnel'])}")

        if best_bridges:
            print(f"\n{Colors.BOLD}{'─'*80}{Colors.RESET}")
            print(f"{Colors.BOLD}🏆 بهترین {len(best_bridges)} پل{Colors.RESET}")
            print(f"{Colors.BOLD}{'─'*80}{Colors.RESET}")
            print(f"\n  {'#':>2}  {'نوع':10s} {'IP':16s} {'پورت':>6} {'best':>8} {'avg':>8} {'jitter':>8}  {'کشور'}")
            print(f"  {'─'*2}  {'─'*10} {'─'*16} {'─'*6} {'─'*8} {'─'*8} {'─'*8}  {'─'*20}")

            for i, bridge in enumerate(best_bridges, 1):
                flag = get_flag(bridge.get('country_code', ''))
                country = f"{flag} {bridge.get('country', 'Unknown')[:15]}"
                lat_c = Colors.GREEN if bridge['latency'] < 200 else (Colors.YELLOW if bridge['latency'] < 500 else Colors.RED)
                jit_c = Colors.GREEN if bridge.get('jitter', 0) < 30 else (Colors.YELLOW if bridge.get('jitter', 0) < 80 else Colors.RED)
                icon  = "🔷" if bridge['type'] == 'obfs4' else "🌐"

                print(f"  {i:>2}. {icon} {bridge['type']:9s} {bridge['ip']:16s} {bridge['port']:>6d} "
                      f"{lat_c}{bridge['latency']:>6.0f}ms{Colors.RESET} "
                      f"{Colors.DIM}{bridge.get('avg_latency',0):>6.0f}ms{Colors.RESET} "
                      f"{jit_c}{bridge.get('jitter',0):>6.0f}ms{Colors.RESET}  "
                      f"{country}")

    optimizer   = CircuitOptimizer()
    suggestions = optimizer.suggest_optimizations(results, stats)

    if not args.quiet:
        print(f"\n{Colors.BOLD}{'='*70}{Colors.RESET}")
        print(f"{Colors.BOLD}💡 پیشنهادها{Colors.RESET}")
        print(f"{Colors.BOLD}{'='*70}{Colors.RESET}\n")
        for w in suggestions.get('warnings', []):
            print(f"  {w}")
        for tip in suggestions.get('tips', []):
            print(f"  {tip}")

    # ذخیره نتایج
    output_path = Path.home() / args.output
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump({
            'results': results,
            'statistics': stats,
            'suggestions': suggestions,
            'tested_at': datetime.now().isoformat()
        }, f, indent=2, ensure_ascii=False)

    if not args.quiet:
        print(f"\n{Colors.GREEN}✓ نتایج: {Colors.BOLD}{output_path}{Colors.RESET}")

    if args.generate_config and best_bridges:
        generate_torrc_config(best_bridges, optimizer, output_file=args.config_name)
    elif args.generate_config:
        print(f"\n{Colors.RED}✗ هیچ پل سالمی برای تولید کانفیگ وجود ندارد{Colors.RESET}")

    if not args.quiet:
        print(f"\n{Colors.BOLD}{'='*70}{Colors.RESET}")
        print(f"{Colors.MAGENTA}💡 نکته:{Colors.RESET} برای مانیتورینگ realtime: {Colors.BOLD}sudo apt install nyx && nyx{Colors.RESET}")
        print(f"{Colors.BOLD}{'='*70}{Colors.RESET}\n")

    sys.exit(0 if stats['alive'] > 0 else 1)


if __name__ == "__main__":
    asyncio.run(main())
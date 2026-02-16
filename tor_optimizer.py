#!/usr/bin/env python3
"""
Tor Bridge Finder & Circuit Optimizer
ابزار تست و بهینه‌سازی پل‌ها و مسیرهای Tor

نسخه نهایی با پشتیبانی کامل از:
- obfs4 و webtunnel bridges
- تست همزمان و async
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
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional, Tuple
import subprocess
import argparse

# رنگ‌ها برای خروجی ترمینال
class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    MAGENTA = '\033[95m'
    CYAN = '\033[96m'
    WHITE = '\033[97m'
    RESET = '\033[0m'
    BOLD = '\033[1m'
    DIM = '\033[2m'

class BridgeTester:
    """تست کننده پل‌های Tor"""
    
    def __init__(self, timeout: int = 10, verbose: bool = True):
        self.timeout = timeout
        self.verbose = verbose
        self.results = []
        self.stats = {
            'total': 0,
            'alive': 0,
            'dead': 0,
            'obfs4_alive': 0,
            'webtunnel_alive': 0,
            'errors': []
        }
    
    def parse_bridge(self, bridge_line: str) -> Optional[Dict]:
        """پارس کردن خط پل"""
        bridge_line = bridge_line.strip()
        
        # obfs4 format: obfs4 IP:PORT fingerprint cert=... iat-mode=...
        obfs4_pattern = r'obfs4\s+(\S+):(\d+)\s+(\S+)\s+(cert=\S+)\s+(iat-mode=\d+)'
        # webtunnel format: webtunnel IP:PORT fingerprint url=...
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
    
    async def test_connection(self, ip: str, port: int) -> Tuple[bool, float]:
        """تست اتصال TCP به پل"""
        start_time = time.time()
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(ip, port),
                timeout=self.timeout
            )
            latency = (time.time() - start_time) * 1000  # به میلی‌ثانیه
            writer.close()
            await writer.wait_closed()
            return True, latency
        except (asyncio.TimeoutError, OSError, ConnectionRefusedError):
            return False, -1
    
    async def test_bridge(self, bridge: Dict) -> Dict:
        """تست یک پل"""
        if self.verbose:
            print(f"{Colors.CYAN}Testing {bridge['type']:10s} bridge: {bridge['ip']:15s}:{bridge['port']:<5d}...{Colors.RESET}", end=' ', flush=True)
        
        is_alive, latency = await self.test_connection(bridge['ip'], bridge['port'])
        
        result = {
            **bridge,
            'alive': is_alive,
            'latency': latency,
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
                latency_color = Colors.GREEN if latency < 200 else (Colors.YELLOW if latency < 500 else Colors.RED)
                print(f"{Colors.GREEN}✓ Alive{Colors.RESET} {Colors.DIM}({latency_color}{latency:.0f}ms{Colors.RESET}{Colors.DIM}){Colors.RESET}")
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
                print(f"{Colors.YELLOW}Warning: Could not parse bridge: {bridge_line}{Colors.RESET}")
        
        print(f"\n{Colors.BOLD}Testing {len(parsed_bridges)} bridges...{Colors.RESET}\n")
        
        tasks = [self.test_bridge(bridge) for bridge in parsed_bridges]
        self.results = await asyncio.gather(*tasks)
        
        return self.results
    
    def get_alive_bridges(self) -> List[Dict]:
        """دریافت پل‌های زنده"""
        return [b for b in self.results if b['alive']]
    
    def get_best_bridges(self, limit: int = 5, bridge_type: Optional[str] = None) -> List[Dict]:
        """دریافت بهترین پل‌ها بر اساس latency"""
        alive = self.get_alive_bridges()
        
        # فیلتر بر اساس نوع
        if bridge_type:
            alive = [b for b in alive if b['type'] == bridge_type]
        
        return sorted(alive, key=lambda x: x['latency'])[:limit]
    
    def get_statistics(self) -> Dict:
        """دریافت آمار کامل"""
        alive = self.get_alive_bridges()
        if alive:
            latencies = [b['latency'] for b in alive]
            avg_latency = sum(latencies) / len(latencies)
            min_latency = min(latencies)
            max_latency = max(latencies)
        else:
            avg_latency = min_latency = max_latency = 0
        
        return {
            **self.stats,
            'success_rate': (self.stats['alive'] / self.stats['total'] * 100) if self.stats['total'] > 0 else 0,
            'avg_latency': avg_latency,
            'min_latency': min_latency,
            'max_latency': max_latency
        }


class CircuitOptimizer:
    """بهینه‌ساز مسیرهای Tor"""
    
    def __init__(self):
        self.control_port = 9051
        self.control_password = None
        self.obfs4_path = "/usr/local/bin/obfs4proxy"
        self.webtunnel_path = "/usr/local/bin/webtunnel"
    
    def check_transport_plugins(self) -> Dict[str, bool]:
        """بررسی وجود pluginهای transport"""
        checks = {}
        
        # بررسی obfs4proxy
        checks['obfs4'] = os.path.exists(self.obfs4_path) and os.access(self.obfs4_path, os.X_OK)
        
        # بررسی webtunnel
        checks['webtunnel'] = os.path.exists(self.webtunnel_path) and os.access(self.webtunnel_path, os.X_OK)
        
        return checks
    
    def connect_to_tor(self) -> bool:
        """اتصال به Tor Control Port"""
        try:
            # بررسی اینکه Tor در حال اجراست
            result = subprocess.run(['pgrep', '-x', 'tor'], 
                                  capture_output=True, text=True)
            if result.returncode != 0:
                print(f"{Colors.RED}Error: Tor is not running{Colors.RESET}")
                return False
            return True
        except Exception as e:
            print(f"{Colors.RED}Error connecting to Tor: {e}{Colors.RESET}")
            return False
    
    def get_circuit_info(self) -> Optional[List[Dict]]:
        """دریافت اطلاعات circuit فعلی از nyx/stem"""
        try:
            # اینجا می‌تونیم از stem استفاده کنیم
            # فعلاً یک mock data برمیگردونیم
            print(f"{Colors.YELLOW}Note: Install 'stem' library for full circuit analysis{Colors.RESET}")
            return None
        except Exception as e:
            print(f"{Colors.RED}Error getting circuit info: {e}{Colors.RESET}")
            return None
    
    def suggest_optimizations(self, bridges: List[Dict], stats: Dict) -> Dict:
        """پیشنهاد بهینه‌سازی‌ها"""
        alive_bridges = [b for b in bridges if b['alive']]
        
        best_bridges = sorted(alive_bridges, key=lambda x: x['latency'])[:5]
        
        suggestions = {
            'summary': {
                'total_bridges': stats['total'],
                'alive_bridges': stats['alive'],
                'dead_bridges': stats['dead'],
                'success_rate': f"{stats['success_rate']:.1f}%",
                'avg_latency': f"{stats['avg_latency']:.0f}ms" if stats['avg_latency'] > 0 else "N/A"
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
        
        # تولید توصیه‌ها
        if stats['alive'] == 0:
            suggestions['warnings'].append("⚠️  هیچ پل سالمی پیدا نشد!")
            suggestions['tips'].append("🔄 پل‌های جدید از torproject.org دریافت کنید")
            suggestions['tips'].append("📧 Email: bridges@torproject.org")
            suggestions['tips'].append("💬 Telegram: @GetBridgesBot")
        elif stats['alive'] < 3:
            suggestions['warnings'].append("⚠️  تعداد پل‌های سالم کم است")
            suggestions['tips'].append("📌 حداقل 3-5 پل سالم برای اتصال پایدار توصیه می‌شود")
        
        if best_bridges:
            avg_latency = stats['avg_latency']
            
            if avg_latency > 1000:
                suggestions['warnings'].append(f"⚠️  Latency بالا: {avg_latency:.0f}ms")
                suggestions['tips'].append("🌍 پل‌های نزدیک‌تر به موقعیت جغرافیایی خود انتخاب کنید")
            elif avg_latency < 200:
                suggestions['tips'].append(f"✅ Latency عالی: {avg_latency:.0f}ms")
            elif avg_latency < 500:
                suggestions['tips'].append(f"✓ Latency خوب: {avg_latency:.0f}ms")
        
        # توصیه بر اساس نوع پل
        obfs4_alive = stats['obfs4_alive']
        webtunnel_alive = stats['webtunnel_alive']
        
        if obfs4_alive > 0 and webtunnel_alive == 0:
            suggestions['tips'].append("ℹ️  فقط obfs4 bridges فعال هستند")
            suggestions['tips'].append("   → سریع‌تر اما قابل شناسایی‌تر")
        elif webtunnel_alive > 0 and obfs4_alive == 0:
            suggestions['tips'].append("ℹ️  فقط webtunnel bridges فعال هستند")
            suggestions['tips'].append("   → امن‌تر اما ممکن است کندتر باشند")
        elif obfs4_alive > 0 and webtunnel_alive > 0:
            suggestions['tips'].append("✅ ترکیب خوبی از obfs4 و webtunnel دارید")
            suggestions['tips'].append("   → بهترین تعادل بین سرعت و امنیت")
        
        # بررسی پراکندگی latency
        if len(best_bridges) >= 3:
            latencies = [b['latency'] for b in best_bridges[:3]]
            if max(latencies) - min(latencies) > 500:
                suggestions['tips'].append("📊 تفاوت زیاد latency بین پل‌ها - ممکن است مشکل شبکه وجود داشته باشد")
        
        return suggestions


def print_banner():
    """چاپ بنر ابزار"""
    banner = f"""
{Colors.MAGENTA}{Colors.BOLD}
╔════════════════════════════════════════════════════════════════════╗
║                                                                    ║
║          🧅 Tor Bridge Finder & Circuit Optimizer 🚀              ║
║                                                                    ║
║               ابزار تست و بهینه‌سازی پل‌های Tor                   ║
║                                                                    ║
╚════════════════════════════════════════════════════════════════════╝
{Colors.RESET}
{Colors.DIM}Version 1.0 | Support: obfs4, webtunnel | Python 3.7+{Colors.RESET}
"""
    print(banner)


def save_results(results: List[Dict], filename: str = "bridge_results.json"):
    """ذخیره نتایج در فایل"""
    output_path = Path("/home/claude") / filename
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\n{Colors.GREEN}Results saved to: {output_path}{Colors.RESET}")


def generate_torrc_config(bridges: List[Dict], optimizer: CircuitOptimizer, output_file: str = "torrc_bridges"):
    """تولید کانفیگ torrc با بهترین پل‌ها"""
    output_path = Path.home() / output_file
    
    # بررسی وجود transport plugins
    plugin_checks = optimizer.check_transport_plugins()
    
    # گروه‌بندی پل‌ها بر اساس نوع
    obfs4_bridges = [b for b in bridges if b['type'] == 'obfs4']
    webtunnel_bridges = [b for b in bridges if b['type'] == 'webtunnel']
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("#" + "="*70 + "\n")
        f.write("# Tor Bridge Configuration\n")
        f.write("# Generated by Tor Bridge Finder & Circuit Optimizer\n")
        f.write(f"# Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"# Total bridges: {len(bridges)}\n")
        f.write("#" + "="*70 + "\n\n")
        
        # تنظیمات اصلی
        f.write("# Enable bridge mode\n")
        f.write("UseBridges 1\n\n")
        
        # ClientTransportPlugin ها
        f.write("# Client Transport Plugins\n")
        f.write("# Make sure these binaries exist on your system\n")
        
        if obfs4_bridges:
            status = "✓" if plugin_checks.get('obfs4', False) else "✗"
            f.write(f"# {status} obfs4proxy: {optimizer.obfs4_path}\n")
            f.write(f"ClientTransportPlugin obfs4 exec {optimizer.obfs4_path}\n")
        
        if webtunnel_bridges:
            status = "✓" if plugin_checks.get('webtunnel', False) else "✗"
            f.write(f"# {status} webtunnel: {optimizer.webtunnel_path}\n")
            f.write(f"ClientTransportPlugin webtunnel exec {optimizer.webtunnel_path}\n")
        
        f.write("\n")
        
        # پل‌های obfs4
        if obfs4_bridges:
            f.write("#" + "-"*70 + "\n")
            f.write(f"# obfs4 Bridges ({len(obfs4_bridges)} bridges)\n")
            f.write("#" + "-"*70 + "\n\n")
            
            for i, bridge in enumerate(obfs4_bridges, 1):
                f.write(f"# Bridge {i} - Latency: {bridge['latency']:.0f}ms\n")
                f.write(f"Bridge {bridge['raw']}\n\n")
        
        # پل‌های webtunnel
        if webtunnel_bridges:
            f.write("#" + "-"*70 + "\n")
            f.write(f"# webtunnel Bridges ({len(webtunnel_bridges)} bridges)\n")
            f.write("#" + "-"*70 + "\n\n")
            
            for i, bridge in enumerate(webtunnel_bridges, 1):
                f.write(f"# Bridge {i} - Latency: {bridge['latency']:.0f}ms\n")
                f.write(f"Bridge {bridge['raw']}\n\n")
        
        # دستورالعمل‌ها
        f.write("#" + "="*70 + "\n")
        f.write("# Installation Instructions\n")
        f.write("#" + "="*70 + "\n\n")
        f.write("# 1. Make sure transport plugins are installed:\n")
        f.write("#    - obfs4proxy: apt install obfs4proxy\n")
        f.write("#    - webtunnel: Download from torproject.org\n\n")
        f.write("# 2. Copy this config to your torrc:\n")
        f.write(f"#    sudo cat {output_file} >> /etc/tor/torrc\n")
        f.write(f"#    OR: cat {output_file} >> ~/.torrc\n\n")
        f.write("# 3. Restart Tor:\n")
        f.write("#    sudo systemctl restart tor\n\n")
        f.write("# 4. Monitor with nyx:\n")
        f.write("#    nyx\n\n")
    
    print(f"\n{Colors.GREEN}✓ Torrc config generated: {Colors.BOLD}{output_path}{Colors.RESET}")
    
    # نمایش هشدارها
    if not plugin_checks.get('obfs4', False) and obfs4_bridges:
        print(f"{Colors.YELLOW}⚠  obfs4proxy not found at {optimizer.obfs4_path}{Colors.RESET}")
        print(f"{Colors.DIM}   Install: sudo apt install obfs4proxy{Colors.RESET}")
    
    if not plugin_checks.get('webtunnel', False) and webtunnel_bridges:
        print(f"{Colors.YELLOW}⚠  webtunnel not found at {optimizer.webtunnel_path}{Colors.RESET}")
        print(f"{Colors.DIM}   Download from: https://gitlab.torproject.org/tpo/anti-censorship/pluggable-transports/webtunnel{Colors.RESET}")
    
    print(f"\n{Colors.CYAN}📝 To use this config:{Colors.RESET}")
    print(f"{Colors.DIM}   1. sudo cat {output_path} >> /etc/tor/torrc{Colors.RESET}")
    print(f"{Colors.DIM}   2. sudo systemctl restart tor{Colors.RESET}")
    print(f"{Colors.DIM}   3. nyx  # to monitor{Colors.RESET}")
    
    return output_path


async def main():
    parser = argparse.ArgumentParser(
        description='Tor Bridge Tester and Circuit Optimizer',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
مثال‌های استفاده:
  # تست پل‌ها از فایل
  ./tor_optimizer.py -f bridges.txt
  
  # تست با timeout سفارشی
  ./tor_optimizer.py -f bridges.txt -t 15
  
  # تولید کانفیگ torrc با بهترین پل‌ها
  ./tor_optimizer.py -f bridges.txt --generate-config
  
  # تست و ذخیره نتایج در فایل JSON
  ./tor_optimizer.py -f bridges.txt -o results.json
  
  # حالت ساکت (بدون خروجی رنگی)
  ./tor_optimizer.py -f bridges.txt --quiet

دریافت پل‌های جدید:
  • https://bridges.torproject.org/
  • Email: bridges@torproject.org
  • Telegram: @GetBridgesBot
        """
    )
    
    parser.add_argument('-f', '--file', 
                       help='مسیر فایل حاوی خطوط پل (هر پل در یک خط)',
                       required=False)
    parser.add_argument('-t', '--timeout',
                       type=int,
                       default=10,
                       help='timeout اتصال به ثانیه (پیش‌فرض: 10)')
    parser.add_argument('-n', '--top-n',
                       type=int,
                       default=5,
                       help='تعداد بهترین پل‌ها برای نمایش (پیش‌فرض: 5)')
    parser.add_argument('-o', '--output',
                       default='bridge_results.json',
                       help='مسیر فایل خروجی JSON (پیش‌فرض: bridge_results.json)')
    parser.add_argument('--generate-config',
                       action='store_true',
                       help='تولید فایل کانفیگ torrc')
    parser.add_argument('--config-name',
                       default='torrc_bridges',
                       help='نام فایل کانفیگ torrc (پیش‌فرض: torrc_bridges)')
    parser.add_argument('--quiet',
                       action='store_true',
                       help='حالت ساکت (کمترین خروجی)')
    parser.add_argument('--obfs4-only',
                       action='store_true',
                       help='فقط پل‌های obfs4 را تست کن')
    parser.add_argument('--webtunnel-only',
                       action='store_true',
                       help='فقط پل‌های webtunnel را تست کن')
    
    args = parser.parse_args()
    
    if not args.quiet:
        print_banner()
    
    # خواندن پل‌ها
    bridges = []
    
    if args.file:
        bridge_file = Path(args.file)
        if not bridge_file.exists():
            print(f"{Colors.RED}✗ خطا: فایل پیدا نشد: {args.file}{Colors.RESET}")
            sys.exit(1)
        
        with open(bridge_file, 'r', encoding='utf-8') as f:
            bridges = [line.strip() for line in f if line.strip() and not line.startswith('#')]
        
        if not args.quiet:
            print(f"{Colors.GREEN}✓{Colors.RESET} {len(bridges)} پل از فایل خوانده شد: {Colors.BOLD}{bridge_file}{Colors.RESET}\n")
    else:
        # نمونه پل‌های تست (اینها فقط برای نمایش هستند)
        if not args.quiet:
            print(f"{Colors.YELLOW}⚠  فایل پل مشخص نشده. استفاده از پل‌های نمونه...{Colors.RESET}\n")
        bridges = [
            "obfs4 192.95.36.142:443 CDF2E852BF539B82BD10E27E9115A31734E378C2 cert=qUVQ0srL1JI/vO6V6m/24anYXiJD3QP2HgzUKQtQ7GRqqUvs7P+tG43RtAqdhLOALP7DJQ iat-mode=1",
            "obfs4 193.11.166.194:27015 2D82C2E354D531A68469ADF7F878FA6060C6BACA cert=4TLQPJrTSaDffMK7Nbao6LC7G9OW/NHkUwIdjLSS3KYf0Nv4/nQiiI8dY2TcsQx01NniOg iat-mode=0",
            "webtunnel 141.148.72.33:443 B9CFEC17E6FE3A2B0CF9D59BA54C62DC5081E2F0 url=https://tahiti.cocodude.com.au/"
        ]
    
    if not bridges:
        print(f"{Colors.RED}✗ هیچ پلی برای تست پیدا نشد!{Colors.RESET}")
        sys.exit(1)
    
    # تست پل‌ها
    if not args.quiet:
        print(f"{Colors.BOLD}{'='*70}{Colors.RESET}")
        print(f"{Colors.BOLD}🔍 شروع تست پل‌ها...{Colors.RESET}")
        print(f"{Colors.BOLD}{'='*70}{Colors.RESET}\n")
    
    tester = BridgeTester(timeout=args.timeout, verbose=not args.quiet)
    results = await tester.test_bridges(bridges)
    
    # فیلتر بر اساس نوع
    if args.obfs4_only:
        results = [r for r in results if r['type'] == 'obfs4']
    elif args.webtunnel_only:
        results = [r for r in results if r['type'] == 'webtunnel']
    
    # دریافت آمار
    stats = tester.get_statistics()
    alive_bridges = tester.get_alive_bridges()
    best_bridges = tester.get_best_bridges(limit=args.top_n)
    
    # نمایش خلاصه نتایج
    if not args.quiet:
        print(f"\n{Colors.BOLD}{'='*70}{Colors.RESET}")
        print(f"{Colors.BOLD}📊 خلاصه نتایج{Colors.RESET}")
        print(f"{Colors.BOLD}{'='*70}{Colors.RESET}\n")
        
        # آمار کلی
        print(f"  {Colors.CYAN}●{Colors.RESET} تعداد کل پل‌ها:          {Colors.BOLD}{stats['total']}{Colors.RESET}")
        
        success_color = Colors.GREEN if stats['success_rate'] > 50 else (Colors.YELLOW if stats['success_rate'] > 20 else Colors.RED)
        print(f"  {Colors.GREEN}●{Colors.RESET} پل‌های زنده:            {Colors.GREEN}{Colors.BOLD}{stats['alive']}{Colors.RESET} {Colors.DIM}({success_color}{stats['success_rate']:.1f}%{Colors.RESET}{Colors.DIM}){Colors.RESET}")
        print(f"  {Colors.RED}●{Colors.RESET} پل‌های مرده:            {Colors.RED}{Colors.BOLD}{stats['dead']}{Colors.RESET}")
        
        if stats['alive'] > 0:
            print(f"\n  {Colors.CYAN}●{Colors.RESET} میانگین latency:        {Colors.BOLD}{stats['avg_latency']:.0f}ms{Colors.RESET}")
            print(f"  {Colors.CYAN}●{Colors.RESET} کمترین latency:         {Colors.GREEN}{stats['min_latency']:.0f}ms{Colors.RESET}")
            print(f"  {Colors.CYAN}●{Colors.RESET} بیشترین latency:        {Colors.RED}{stats['max_latency']:.0f}ms{Colors.RESET}")
        
        # آمار بر اساس نوع
        print(f"\n  {Colors.MAGENTA}▸{Colors.RESET} obfs4 bridges:          {Colors.BOLD}{stats['obfs4_alive']}{Colors.RESET} زنده / {len([b for b in results if b['type'] == 'obfs4'])} کل")
        print(f"  {Colors.MAGENTA}▸{Colors.RESET} webtunnel bridges:      {Colors.BOLD}{stats['webtunnel_alive']}{Colors.RESET} زنده / {len([b for b in results if b['type'] == 'webtunnel'])} کل")
        
        # بهترین پل‌ها
        if best_bridges:
            print(f"\n{Colors.BOLD}{'─'*70}{Colors.RESET}")
            print(f"{Colors.BOLD}🏆 بهترین {len(best_bridges)} پل (بر اساس latency){Colors.RESET}")
            print(f"{Colors.BOLD}{'─'*70}{Colors.RESET}\n")
            
            for i, bridge in enumerate(best_bridges, 1):
                type_icon = "🔷" if bridge['type'] == 'obfs4' else "🌐"
                latency_color = Colors.GREEN if bridge['latency'] < 200 else (Colors.YELLOW if bridge['latency'] < 500 else Colors.RED)
                
                print(f"  {i}. {type_icon} {Colors.BOLD}{bridge['type']:10s}{Colors.RESET} │ "
                      f"{bridge['ip']:15s}:{bridge['port']:<5d} │ "
                      f"{latency_color}{bridge['latency']:>6.0f}ms{Colors.RESET}")
    
    # بهینه‌سازی و توصیه‌ها
    optimizer = CircuitOptimizer()
    suggestions = optimizer.suggest_optimizations(results, stats)
    
    if not args.quiet:
        print(f"\n{Colors.BOLD}{'='*70}{Colors.RESET}")
        print(f"{Colors.BOLD}💡 پیشنهادها و توصیه‌ها{Colors.RESET}")
        print(f"{Colors.BOLD}{'='*70}{Colors.RESET}\n")
        
        # هشدارها
        if suggestions['warnings']:
            for warning in suggestions['warnings']:
                print(f"  {warning}")
            print()
        
        # نکات
        if suggestions['tips']:
            for tip in suggestions['tips']:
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
        print(f"\n{Colors.GREEN}✓ نتایج در فایل ذخیره شد: {Colors.BOLD}{output_path}{Colors.RESET}")
    
    # تولید کانفیگ
    if args.generate_config and best_bridges:
        generate_torrc_config(best_bridges, optimizer, output_file=args.config_name)
    elif args.generate_config and not best_bridges:
        print(f"\n{Colors.RED}✗ هیچ پل سالمی برای تولید کانفیگ وجود ندارد{Colors.RESET}")
    
    # پیام پایانی
    if not args.quiet:
        print(f"\n{Colors.BOLD}{'='*70}{Colors.RESET}")
        print(f"{Colors.MAGENTA}💡 نکته:{Colors.RESET} برای مانیتورینگ realtime از {Colors.BOLD}nyx{Colors.RESET} استفاده کنید")
        print(f"{Colors.DIM}   sudo apt install nyx && nyx{Colors.RESET}")
        print(f"{Colors.BOLD}{'='*70}{Colors.RESET}\n")
    
    # خروج با کد مناسب
    if stats['alive'] == 0:
        sys.exit(1)
    else:
        sys.exit(0)


if __name__ == "__main__":
    asyncio.run(main())
#!/usr/bin/env python3
"""
Tor Bridge Finder & Circuit Optimizer
ابزار تست و بهینه‌سازی پل‌ها و مسیرهای Tor
"""

import asyncio
import socket
import time
import json
import re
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
    RESET = '\033[0m'
    BOLD = '\033[1m'

class BridgeTester:
    """تست کننده پل‌های Tor"""
    
    def __init__(self, timeout: int = 10):
        self.timeout = timeout
        self.results = []
    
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
        print(f"{Colors.CYAN}Testing {bridge['type']} bridge: {bridge['ip']}:{bridge['port']}...{Colors.RESET}", end=' ')
        
        is_alive, latency = await self.test_connection(bridge['ip'], bridge['port'])
        
        result = {
            **bridge,
            'alive': is_alive,
            'latency': latency,
            'tested_at': datetime.now().isoformat()
        }
        
        if is_alive:
            print(f"{Colors.GREEN}✓ Alive ({latency:.0f}ms){Colors.RESET}")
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
    
    def get_best_bridges(self, limit: int = 5) -> List[Dict]:
        """دریافت بهترین پل‌ها بر اساس latency"""
        alive = self.get_alive_bridges()
        return sorted(alive, key=lambda x: x['latency'])[:limit]


class CircuitOptimizer:
    """بهینه‌ساز مسیرهای Tor"""
    
    def __init__(self):
        self.control_port = 9051
        self.control_password = None
    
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
    
    def suggest_optimizations(self, bridges: List[Dict]) -> Dict:
        """پیشنهاد بهینه‌سازی‌ها"""
        alive_count = len([b for b in bridges if b['alive']])
        total_count = len(bridges)
        
        best_bridges = sorted(
            [b for b in bridges if b['alive']], 
            key=lambda x: x['latency']
        )[:3]
        
        suggestions = {
            'summary': {
                'total_bridges': total_count,
                'alive_bridges': alive_count,
                'success_rate': f"{(alive_count/total_count*100):.1f}%" if total_count > 0 else "0%"
            },
            'recommended_bridges': best_bridges,
            'tips': []
        }
        
        # تولید توصیه‌ها
        if alive_count == 0:
            suggestions['tips'].append("⚠️  No working bridges found. Request new bridges from torproject.org")
        elif alive_count < 3:
            suggestions['tips'].append("⚠️  Very few working bridges. Consider getting more bridges")
        
        if best_bridges:
            avg_latency = sum(b['latency'] for b in best_bridges) / len(best_bridges)
            if avg_latency > 1000:
                suggestions['tips'].append(f"⚠️  High latency ({avg_latency:.0f}ms). Consider bridges closer to your location")
            elif avg_latency < 200:
                suggestions['tips'].append(f"✓ Excellent latency ({avg_latency:.0f}ms)")
        
        # توصیه بر اساس نوع پل
        obfs4_count = len([b for b in best_bridges if b['type'] == 'obfs4'])
        webtunnel_count = len([b for b in best_bridges if b['type'] == 'webtunnel'])
        
        if obfs4_count > webtunnel_count:
            suggestions['tips'].append("ℹ️  obfs4 bridges are generally faster but easier to detect")
        elif webtunnel_count > obfs4_count:
            suggestions['tips'].append("ℹ️  webtunnel bridges are harder to detect but may be slower")
        
        return suggestions


def print_banner():
    """چاپ بنر ابزار"""
    banner = f"""
{Colors.MAGENTA}{Colors.BOLD}
╔════════════════════════════════════════════════════════════╗
║        Tor Bridge Finder & Circuit Optimizer              ║
║        ابزار تست و بهینه‌سازی پل‌های Tor                  ║
╚════════════════════════════════════════════════════════════╝
{Colors.RESET}
"""
    print(banner)


def save_results(results: List[Dict], filename: str = "bridge_results.json"):
    """ذخیره نتایج در فایل"""
    output_path = Path("/home/claude") / filename
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\n{Colors.GREEN}Results saved to: {output_path}{Colors.RESET}")


def generate_torrc_config(bridges: List[Dict], output_file: str = "torrc_bridges"):
    """تولید کانفیگ torrc با بهترین پل‌ها"""
    output_path = Path("/home/claude") / output_file
    
    with open(output_path, 'w') as f:
        f.write("# Tor Bridge Configuration\n")
        f.write("# Generated by Tor Bridge Finder\n")
        f.write(f"# Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        f.write("UseBridges 1\n\n")
        
        for i, bridge in enumerate(bridges, 1):
            f.write(f"# Bridge {i} - Latency: {bridge['latency']:.0f}ms\n")
            f.write(f"Bridge {bridge['raw']}\n\n")
    
    print(f"{Colors.GREEN}Torrc config generated: {output_path}{Colors.RESET}")
    print(f"{Colors.CYAN}Add these lines to your /etc/tor/torrc or ~/.torrc{Colors.RESET}")


async def main():
    parser = argparse.ArgumentParser(
        description='Tor Bridge Tester and Circuit Optimizer',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Test bridges from a file
  ./tor_optimizer.py -f bridges.txt
  
  # Test bridges with custom timeout
  ./tor_optimizer.py -f bridges.txt -t 15
  
  # Generate torrc config with best bridges
  ./tor_optimizer.py -f bridges.txt --generate-config
        """
    )
    
    parser.add_argument('-f', '--file', 
                       help='File containing bridge lines (one per line)',
                       required=False)
    parser.add_argument('-t', '--timeout',
                       type=int,
                       default=10,
                       help='Connection timeout in seconds (default: 10)')
    parser.add_argument('-n', '--top-n',
                       type=int,
                       default=5,
                       help='Number of best bridges to show (default: 5)')
    parser.add_argument('--generate-config',
                       action='store_true',
                       help='Generate torrc configuration file')
    
    args = parser.parse_args()
    
    print_banner()
    
    # خواندن پل‌ها
    bridges = []
    
    if args.file:
        bridge_file = Path(args.file)
        if not bridge_file.exists():
            print(f"{Colors.RED}Error: File not found: {args.file}{Colors.RESET}")
            return
        
        with open(bridge_file, 'r') as f:
            bridges = [line.strip() for line in f if line.strip() and not line.startswith('#')]
    else:
        # نمونه پل‌های تست (اینها فقط برای نمایش هستند)
        print(f"{Colors.YELLOW}No bridge file specified. Using sample bridges...{Colors.RESET}")
        bridges = [
            "obfs4 192.95.36.142:443 CDF2E852BF539B82BD10E27E9115A31734E378C2 cert=qUVQ0srL1JI/vO6V6m/24anYXiJD3QP2HgzUKQtQ7GRqqUvs7P+tG43RtAqdhLOALP7DJQ iat-mode=1",
            "obfs4 193.11.166.194:27015 2D82C2E354D531A68469ADF7F878FA6060C6BACA cert=4TLQPJrTSaDffMK7Nbao6LC7G9OW/NHkUwIdjLSS3KYf0Nv4/nQiiI8dY2TcsQx01NniOg iat-mode=0",
            "webtunnel 141.148.72.33:443 B9CFEC17E6FE3A2B0CF9D59BA54C62DC5081E2F0 url=https://tahiti.cocodude.com.au/"
        ]
    
    if not bridges:
        print(f"{Colors.RED}No bridges to test!{Colors.RESET}")
        return
    
    # تست پل‌ها
    tester = BridgeTester(timeout=args.timeout)
    results = await tester.test_bridges(bridges)
    
    # نمایش خلاصه نتایج
    alive_bridges = tester.get_alive_bridges()
    best_bridges = tester.get_best_bridges(limit=args.top_n)
    
    print(f"\n{Colors.BOLD}{'='*60}{Colors.RESET}")
    print(f"{Colors.BOLD}Test Summary:{Colors.RESET}")
    print(f"  Total bridges tested: {len(results)}")
    print(f"  Alive bridges: {Colors.GREEN}{len(alive_bridges)}{Colors.RESET}")
    print(f"  Dead bridges: {Colors.RED}{len(results) - len(alive_bridges)}{Colors.RESET}")
    print(f"  Success rate: {Colors.YELLOW}{len(alive_bridges)/len(results)*100:.1f}%{Colors.RESET}")
    
    if best_bridges:
        print(f"\n{Colors.BOLD}Top {len(best_bridges)} Bridges (by latency):{Colors.RESET}")
        for i, bridge in enumerate(best_bridges, 1):
            print(f"  {i}. {Colors.GREEN}{bridge['type']}{Colors.RESET} - "
                  f"{bridge['ip']}:{bridge['port']} - "
                  f"{Colors.CYAN}{bridge['latency']:.0f}ms{Colors.RESET}")
    
    # بهینه‌سازی و توصیه‌ها
    optimizer = CircuitOptimizer()
    suggestions = optimizer.suggest_optimizations(results)
    
    print(f"\n{Colors.BOLD}Optimization Suggestions:{Colors.RESET}")
    for tip in suggestions['tips']:
        print(f"  {tip}")
    
    # ذخیره نتایج
    save_results(results)
    
    # تولید کانفیگ
    if args.generate_config and best_bridges:
        generate_torrc_config(best_bridges)
    
    print(f"\n{Colors.MAGENTA}Tip: Use 'nyx' to monitor your Tor circuits in real-time{Colors.RESET}")
    print(f"{Colors.BOLD}{'='*60}{Colors.RESET}\n")


if __name__ == "__main__":
    asyncio.run(main())
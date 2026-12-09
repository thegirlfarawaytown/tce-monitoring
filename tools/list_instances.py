#!/usr/bin/env python3
# -*- coding: utf8 -*-
"""
简单列出所有CVM实例
"""
import os
import sys
import json

# 从未安装的仓库根目录导入 cvm_exporter / tcecloud
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cvm_exporter.config import SECRET_ID, SECRET_KEY, CVM_ENDPOINT, REGION

from tcecloud.common import credential
from tcecloud.common.profile.client_profile import ClientProfile
from tcecloud.common.profile.http_profile import HttpProfile
from tcecloud.cvm.v20170312 import cvm_client, models as cvm_models


def list_all_instances():
    try:
        cred = credential.Credential(SECRET_ID, SECRET_KEY)
        httpProfile = HttpProfile()
        httpProfile.endpoint = CVM_ENDPOINT
        clientProfile = ClientProfile()
        clientProfile.httpProfile = httpProfile
        client = cvm_client.CvmClient(cred, REGION, clientProfile)

        req = cvm_models.DescribeInstancesRequest()
        params = {}
        req.from_json_string(json.dumps(params))
        resp = client.DescribeInstances(req)
        result = json.loads(resp.to_json_string())
        if "Response" in result:
            result = result["Response"]

        instances = []
        for ins in result.get("InstanceSet", []):
            private_ip_list = ins.get("PrivateIpAddresses", [])
            private_ip = private_ip_list[0] if private_ip_list else ""
            public_ip_list = ins.get("PublicIpAddresses", [])
            public_ip = public_ip_list[0] if public_ip_list else ""
            placement = ins.get("Placement", {})
            zone = placement.get("Zone", "") if placement else ""
            instances.append({
                "instance_id": ins.get("InstanceId"),
                "instance_name": ins.get("InstanceName", ins.get("InstanceId")),
                "private_ip": private_ip,
                "public_ip": public_ip,
                "zone": zone,
                "instance_state": ins.get("InstanceState", ""),
            })
        return instances
    except Exception as e:
        print(f"获取实例列表失败: {e}")
        import traceback
        traceback.print_exc()
        return []


def main():
    print("=" * 80)
    print("CVM 实例列表")
    print("=" * 80)

    instances = list_all_instances()

    if not instances:
        print("\n未找到任何实例")
        return

    print(f"\n找到 {len(instances)} 个实例:\n")
    for i, ins in enumerate(instances, 1):
        print(f"{i}. {ins['instance_id']}")
        print(f"   名称: {ins['instance_name']}")
        print(f"   私网IP: {ins['private_ip']}")
        print(f"   公网IP: {ins['public_ip']}")
        print(f"   可用区: {ins['zone']}")
        print(f"   状态: {ins['instance_state']}")
        print()


if __name__ == "__main__":
    main()

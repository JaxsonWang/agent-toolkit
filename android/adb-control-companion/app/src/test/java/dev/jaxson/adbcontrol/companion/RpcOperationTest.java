package dev.jaxson.adbcontrol.companion;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;

import org.junit.Test;

public final class RpcOperationTest {
    @Test
    public void everyDeclaredOperationRoutesByItsWireName() {
        for (RpcOperation operation : RpcOperation.values()) {
            assertEquals(operation, RpcOperation.fromWireName(operation.wireName));
        }
    }

    @Test
    public void unknownOperationHasNoRoute() {
        assertNull(RpcOperation.fromWireName("unknown"));
    }
}
